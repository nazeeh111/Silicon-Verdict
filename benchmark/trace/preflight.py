"""Replay the original inputs and all acquisition reports on a clean checkout."""

import argparse
import json
import subprocess
from collections import Counter
from pathlib import Path

from manufacturing.records import REPOSITORY, digest, formatted, require, tree

from . import evidence, issue, repair, seal

INDEX = issue.HERE / "screening.json"
ORIGINAL = "3f6531b127faf8d0e9bc430afe0a445c525b74f2"
CORRECTED = "f1d39553ed066b01a8f38a3088556501d9f10dc7"
RUNTIME = "2c6aa97c0f02d35613edddc78e436fa8cb86bd7e"
TIMEOUT = "5403d4e409b7775a65dface8f6f1e793a30a3f69"
POLICY = (
    "benchmark/trace/blocks.py",
    "benchmark/trace/eda.py",
    "benchmark/trace/issue.py",
    "benchmark/trace/inspect_run.py",
    "benchmark/trace/ticks.py",
    "benchmark/trace/design.sdc",
    "benchmark/trace/read.tcl",
    "benchmark/trace/route.tcl",
    "benchmark/trace/model.py",
    "benchmark/trace/roster.json",
    "benchmark/trace/sizes.json",
    "benchmark/portability/flow.py",
    "characterization/library.py",
    "scripts/ci-toolchain.sh",
)
ROUTE = "benchmark/trace/route.tcl"
ENGINE = "benchmark/trace/eda.py"


def git(*args):
    return subprocess.check_output(["git", *args]).decode("ascii").strip()


def inventory(sha):
    raw = git("ls-tree", "-r", sha, "--", *POLICY)
    rows = {}
    for line in raw.splitlines():
        part, k = line.split("\t", 1)
        mode, kind, h = part.split()
        require(kind == "blob" and mode in ("100644", "100755"), "unexpected resource")
        rows[k] = h
    require(set(rows) == set(POLICY), "source inventory")
    return rows


def same_recipe(manifest):
    # Two narrowly scoped changes. Check actual tree identities for every job.
    base = inventory(ORIGINAL)
    recipe = inventory(CORRECTED)
    latest = inventory(RUNTIME)
    require(
        [k for k in base if base[k] != recipe[k]] == [ROUTE]
        and [k for k in latest if latest[k] != recipe[k]] == [ENGINE],
        "reference commits",
    )
    checked = {}
    for k, data in manifest.items():
        head = data["basis"]["head"]
        if head not in checked:
            checked[head] = inventory(head)
        observed = checked[head]
        allowed = (
            [latest]
            if data["phase"] == "evaluate"
            else [base, recipe, latest]
            if data["phase"] == "new"
            else [recipe, latest]
        )
        require(observed in allowed, "changed implementation recipe " + k)
    return len(checked)


def ticket(records):
    return {
        k: {
            "phase": d["phase"],
            "basis": d["basis"],
            "observations": digest(formatted(d)),
        }
        for k, d in sorted(records.items())
    }


def register(directory):
    require(not INDEX.exists() and seal.LOCK is None, "already registered")
    records = seal.collect(directory, issue.read())
    data = ticket(records)
    same_recipe(data)
    with INDEX.open("xb") as f:
        f.write(formatted(data))
    return data


def interrupted(records, fetch):
    old = tree(TIMEOUT, fetch)
    meta = json.loads(old.pop("manifest.json"))
    old.pop("README.md")
    require(
        meta["conclusion"] == "failure"
        and meta["html_url"] == REPOSITORY + "/actions/runs/50526721136"
        and meta["files"] == {k: digest(v) for k, v in old.items()},
        "initial add-24 evidence",
    )
    slot = records["add-24"]["basis"]
    _, new = evidence.certified(slot["run"], slot["git"], "prior")
    require(len(old) == 30 and set(old) == set(new), "add-24 reports")
    pending = []
    for k in sorted(old):
        a = json.loads(old[k])["info"]
        b = json.loads(new[k])["info"]
        require(a["task"] == b["task"] and b["success"], "different logic")
        if a["success"]:
            require(a["result"] == b["result"], "interrupted batch drift")
        else:
            require("TimeoutExpired" in a["error"], "unexpected interruption")
            pending.append(k)
    require(
        pending == ["audit/trace/records/add-24-skip8-asic-right.json"],
        "unexpected missing layouts",
    )
    return len(old) - len(pending)


def rebuild(fetch):
    require(INDEX.is_file(), "missing index")
    pins = json.loads(INDEX.read_bytes())
    board = issue.read()
    require(set(pins) == set(board["tasks"]), "case census")
    heads = same_recipe(pins)
    reports = {}
    totals = Counter()
    for k, entry in sorted(pins.items()):
        b = entry["basis"]
        item = evidence.inventory(k, entry["phase"], (b["run"], b["git"]), fetch)
        require(ticket({k: item})[k] == entry, "observation mismatch " + k)
        reports[k] = item
        stats = evidence.stats(item)
        totals.update(stats)
        print(k, b["run"], stats, flush=True)
    check = repair.compare(reports, fetch)
    retried = interrupted(reports, fetch)
    model = seal.forecast(board, reports)
    a, b = digest(formatted(reports)), digest(formatted(model))
    if seal.LOCK:
        x, y = seal.read()
        require(x == reports and model == y, "stored data drift")
    print(
        "::notice title=Trace source replay::",
        heads,
        "source commits",
        dict(totals),
        check,
        "repeat",
        retried,
    )
    print(
        "::notice title=Trace forecasts::", a, b, model["independent_check"], flush=True
    )
    return reports, model


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--register", type=Path)
    cli.add_argument("--fetch", action="store_true")
    a = cli.parse_args()
    if a.register:
        print(len(register(a.register)), "indexed")
    else:
        rebuild(a.fetch)
