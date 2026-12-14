"""Acquire every registered label, preserving diagnostics before rejecting a phase."""

import argparse
import json
import subprocess
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

from . import asic, io, issue, logic, rank, timing
from .sources import LABELS, WORK, dump, need, put, sha


def read(stage, label, source, meta, files, prior=None):
    need(meta["source"] == sha(source.encode()), "source hash")
    if meta["success"] is not True:
        need(
            meta["success"] is False
            and isinstance(meta["error"], str)
            and meta["error"],
            "incomplete failure",
        )
        return {"success": False, "error": meta["error"]}
    need(meta["error"] is None, "unexpected tool error")
    if stage == "logic":
        result = logic.inspect(label, source, files)
    else:
        result = timing.mapped(label, source, files)
        if stage == "placed":
            need(result == prior["forecasts"][label]["asic"], "ideal replay")
            result = {
                "mapped": result,
                "sides": {s: timing.placed(files, s) for s in asic.SIDES},
            }
    return {"success": True, "observation": result}


def job(stage, label, source, prior):
    begin = time.monotonic()
    folder = WORK / stage / label
    folder.mkdir(exist_ok=False, parents=True)
    print("START", stage, label, sha(source.encode()), flush=True)
    problem = None
    try:
        if stage == "logic":
            logic.generate(label, source, folder)
        else:
            expected = (
                prior["forecasts"][label]["asic"]["map"] if stage == "placed" else None
            )
            asic.generate(label, source, folder, expected)
    except (RuntimeError, ValueError, subprocess.SubprocessError, OSError):
        problem = traceback.format_exc()[-1800:]
    meta, files = io.capture(stage, label, folder, source, problem is None, problem)
    try:
        check = read(stage, label, source, meta, files, prior)
    except (KeyError, RuntimeError, TypeError, ValueError, IndexError):
        check = {"success": False, "inspection": traceback.format_exc()[-1800:]}
    print(
        "FINISH",
        stage,
        label,
        round(time.monotonic() - begin, 2),
        check["success"],
        check.get("error", check.get("inspection", "")),
        flush=True,
    )
    return check


def versions(stage):
    def get(*args):
        p = subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=45,
            check=True,
        )
        return p.stdout.decode().splitlines()[0]

    tags = {"yosys": get("yosys", "-V"), "python": sys.version.split()[0]}
    if stage == "logic":
        tags.update(
            nextpnr=get("nextpnr-ice40", "--version"), iverilog=get("iverilog", "-V")
        )
    else:
        tags.update(sta=get("sta", "-version"), openroad=get("openroad", "-version"))
    return tags


def phase(stage, only=None):
    need(stage in ("logic", "mapped", "placed"), "stage")
    inputs = issue.verified()
    if stage != "logic":
        asic.flow.pdk(False)
    prior = json.loads(issue.BEFORE.read_bytes()) if stage == "placed" else None
    if prior is not None:
        need(rank.freeze(prior["forecasts"]) == prior, "changed pair selection")
    tools = versions(stage)
    print(tools, flush=True)
    if only is not None:
        print(job(stage, only, inputs[only], prior)["success"])
        return
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(
            pool.map(lambda name: job(stage, name, inputs[name], prior), LABELS)
        )
    checked = dict(zip(LABELS, rows, strict=True))
    result = {
        "stage": stage,
        "tools": tools,
        "programs": sha(issue.SOURCE.read_bytes()),
        "before": sha(issue.BEFORE.read_bytes()) if prior else None,
        "rows": checked,
        "physical": False,
        "approved": False,
    }
    put(io.RECORDS / (stage + ".json"), dump(result))
    need(
        all(x["success"] for x in rows),
        "one or more tool or verification failures. Retain all records.",
    )
    print("Verified", stage, len(checked), "methods", sha(dump(result)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("logic", "mapped", "placed"))
    parser.add_argument("--only", choices=LABELS)
    args = parser.parse_args()
    phase(args.stage, args.only)
