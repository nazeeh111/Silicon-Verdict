"""Replay both compressor searches from the two sealed CPU job records."""

import argparse
import json
from collections import Counter
from hashlib import sha256

from asic.recurrence import archives

from .program import HERE, MODES, RELEASE, audit, canonical, need

STAGE = "process-sparse-issue"
PREFIX = "audit/sparse/records/"
INPUTS = ("programs.json", "environment.json")
ROOT = HERE / "records"
RUNS = {
    "replay": (
        "8205a479f5c0ebfa7218c547a0a338db6c728ac8",
        "642cca9e9c44803117e0f39e698751cc065cc0b2",
        "51628002760",
    ),
    "first": (
        "8205a479f5c0ebfa7218c547a0a338db6c728ac8",
        "750a62d5125c9d0fedd2973f61b63a6928740362",
        "51627748576",
    ),
}


def verify(trial, receipt, items):
    meta = archives.check(receipt, STAGE)
    need(
        (meta["head_sha"], receipt["pin"]["commit"], receipt["pin"]["run"])
        == RUNS[trial],
        "unregistered origin",
    )
    need(set(meta["files"]) == {PREFIX + n for n in INPUTS}, "unexpected files")
    for name, data in items.items():
        need(
            sha256(canonical(data)).hexdigest() == meta["files"][PREFIX + name],
            "noncanonical data",
        )
    env = items["environment.json"]
    need(
        env["source"] == RELEASE["source"]
        and env["threads"] == 1
        and env["pytorch"].split("+")[0] == "2.9.1"
        and env["numpy"] == "2.5.5"
        and env["safetensors"] == "0.6.2",
        "inference versions",
    )
    return audit(items["programs.json"])


def read(trial="first", raw=False, fetch=False):
    root = ROOT / trial
    items, receipt = archives.read(STAGE, INPUTS, prefix=PREFIX, root=root)
    chosen = verify(trial, receipt, items)
    if raw:
        archives.raw(receipt, STAGE, fetch)
    return items, chosen


def admit(trial):
    _, commit, run = RUNS[trial]
    receipt, files = archives.seal(run, commit, STAGE)
    items = {name: json.loads(files[PREFIX + name]) for name in INPUTS}
    verify(trial, receipt, items)
    archives.retain(receipt, STAGE, files, INPUTS, prefix=PREFIX, root=ROOT / trial)
    read(trial)


def describe(record, chosen):
    groups = {}
    by_method = {}
    for g in record["groups"]:
        method, p = g["method"], g["p"]
        groups[p, method] = g
    for method in MODES:
        calls = 0
        solved = programs = 0
        visits = Counter()
        families = []
        for p in range(4):
            group = groups[p, method]
            visits.update(group["visits"])
            calls += sum(x["calls"] for x in group["cases"])
            programs += sum(len(x["programs"]) for x in group["cases"])
            families.append(sum(bool(x["programs"]) for x in group["cases"]))
            solved += families[-1]
        by_method[method] = {
            "calls": calls,
            "solved": solved,
            "per_family": families,
            "retained": programs,
            "experts": len(visits),
            "most_visits": max(visits.values(), default=0),
        }
    compare = {}
    for other in ("dense", "shift", "contract"):
        stats = []
        for p in range(4):
            cell = dict.fromkeys(
                [
                    "sparse_only",
                    "control_only",
                    "neither",
                    "both",
                    "equal_program",
                    "lower",
                    "tied",
                    "higher",
                ],
                0,
            )
            for m in range(8):
                x, y = chosen[p, m, "sparse"], chosen[p, m, other]
                if x and y:
                    cell["both"] += 1
                    cell["equal_program"] += int(x == y)
                    gap = x["charge"] - y["charge"]
                    cell["lower" if gap < 0 else "higher" if gap > 0 else "tied"] += 1
                else:
                    cell[
                        "sparse_only" if x else "control_only" if y else "neither"
                    ] += 1
            stats.append(cell)
        compare[other] = stats
    return {"methods": by_method, "paired": compare}


def replay(raw=False, fetch=False):
    items, chosen = read("first", raw, fetch)
    again, other = read("replay", raw, fetch)
    primary = items["programs.json"]
    secondary = again["programs.json"]
    return {
        "record_identical": canonical(primary) == canonical(secondary),
        "first_changed": sum(v != other[k] for k, v in chosen.items()),
        "first": describe(primary, chosen),
        "replay": describe(secondary, other),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--admit", choices=RUNS, help=argparse.SUPPRESS)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    opt = cli.parse_args()
    if opt.admit:
        admit(opt.admit)
    else:
        need(not opt.fetch or opt.raw, "use --fetch with --raw")
        print(json.dumps(replay(opt.raw, opt.fetch), sort_keys=True, indent=2))
