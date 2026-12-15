"""Use the existing fixed 32 x 9 study with different tasks and source logic."""

import argparse
import json
import sys
import zlib
from base64 import b64encode
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "unmapped"))
import acquire as a
import compiler as c
import evidence
import issue
import judgment
import recipe_guard
from rewrite import encoded, require, sha

BUILD = c.r.ROOT / "build/gain"
DATA = c.ROOT
BEFORE = DATA / "before-layout.json"
PICKS = DATA / "decisions.json"
STAGES = ("prepare", "left", "right")


def save(job, receipt):
    suffix = {".v", ".log", ".ys", ".spef", ".def", ".rpt"}
    files = {
        p.relative_to(job).as_posix(): p.read_bytes().decode()
        for p in sorted(job.rglob("*"))
        if p.is_file() and p.suffix in suffix
    }
    raw = encoded(files)
    require(
        0 < len(raw) < 8_000_000 and b"/Users/" not in raw,
        "archive size or absolute paths",
    )
    (issue.OUT / (job.name + ".json")).write_bytes(
        encoded(
            {
                "receipt": receipt,
                "sha256": sha(raw),
                "uncompressed_bytes": len(raw),
                "body": b64encode(zlib.compress(raw, 9)).decode("ascii"),
            }
        )
    )


@contextmanager
def linked(ledger):
    """Use the unchanged nine-label validators. Keep their original module bindings on exit."""
    previous = []

    def bind(which, **fields):
        for k, v in fields.items():
            previous.append((which, k, getattr(which, k)))
            setattr(which, k, v)

    try:
        bind(c.r, FRAME=c.FRAME, METHODS=c.METHODS)
        bind(issue, DATA=DATA, LOCK=c.PROGRAMS, BUILD=BUILD, OUT=BUILD / "records")
        bind(a, OPT=c.METHODS, PREPARE=DATA / "prepare.json", NEXT=BEFORE)
        bind(judgment, METHODS=c.METHODS)
        bind(evidence, NETS=DATA / "network.json")
        with issue.toolchain({"sample": ledger["frame"], "stress": []}, ledger) as p:
            require(
                len(p.JOBS) == len(set(p.JOBS)) == 288
                and list(p.TASKS) == c.panel()
                and all((t, m) in p.JOBS for t in c.panel() for m in c.METHODS),
                "different graph set",
            )
            bind(p.flow, archive=save)
            yield p
    finally:
        for mod, k, v in reversed(previous):
            setattr(mod, k, v)


def recipe(p, task, method, phase, blob):
    mark, files = p.reader.unpack(blob)
    recipe_guard.verify(p, task, method, phase, mark, files, depth=3, full=True)
    return files


def choices(ledger, before, sheet):
    result = {}
    for task in c.panel():
        result[task] = {}
        costs = before["choices"][task]["cost"]["mapped_fs"]
        for policy, partner in ledger["choices"][task]["partners"].items():
            pair = ["signed", partner]
            require(
                ledger["programs"][task][pair[0]]["source"]
                != ledger["programs"][task][pair[1]]["source"],
                "alias",
            )
            eligible = [
                m for m in pair if sheet[task, m]["ideal"]["limit_violations"] == 0
            ]
            result[task][policy] = {
                "partners": pair,
                "mapped_fs": [costs[m] for m in pair],
                "select": min(pair, key=costs.get),
                "clear": min(eligible, key=costs.get) if eligible else None,
            }
    return {
        "schema": "sv-gain-routing-lock-1",
        "physical": False,
        "approved": False,
        "sources": c.REGISTER,
        "ideal": sha(encoded(before)),
        "tasks": result,
    }


def decision(ledger, p):
    before = a.baseline(ledger, p)
    sheet = a.validate_sheet(json.loads(a.PREPARE.read_bytes()), "prepare", ledger, p)
    return before, choices(ledger, before, sheet)


def confirm(ledger, p):
    initial, prediction = decision(ledger, p)
    require(
        encoded(initial) == BEFORE.read_bytes()
        and encoded(prediction) == PICKS.read_bytes(),
        "unfrozen mapping",
    )


def run(phase):
    ledger = c.load()
    with linked(ledger) as p:
        if phase == "fpga":
            a.fpga(ledger, p)
        elif phase == "check":
            for t, m in p.JOBS:
                item = p.Graph(*p.TASKS[t], m)
                require(
                    item.render() == p.flow.Graph(*p.TASKS[t], m).render()
                    and sorted(item.ops)
                    == sorted(tuple(v) for v in ledger["programs"][t][m]["ops"]),
                    "wrong generator",
                )
            print("Verified 288 programs")
        elif phase == "verify":
            confirm(ledger, p)
        else:
            if phase != "prepare":
                confirm(ledger, p)
            a.physical(phase, ledger, p)
            for t, m in p.JOBS:
                recipe(p, t, m, phase, (p.OUT / (t + "_" + m + ".json")).read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=(*STAGES, "check", "fpga", "verify"))
    run(parser.parse_args().phase)
