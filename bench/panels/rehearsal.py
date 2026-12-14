"""Regenerate the entire synthetic archive, or check a previous rehearsal."""

import argparse
from collections import Counter
from pathlib import Path

from ..model import dumps, loads, require, sha
from . import archive, compressed, fixture, model, plan

EXPECTED = Path(__file__).with_name("rehearsal.json")
SHARED = EXPECTED.with_name("shared.json")
FILES = (
    "plan.json",
    "settings.json",
    "procedure.txt",
    "commands.jsonl",
    "raw/events.jsonl",
    "analysis.json",
)


def audit(root, key, suite=None):
    p = root / (suite or key)
    lock = p / "plan.json"
    pin = (p / "pin.txt").read_text().strip()
    procedure = p / "procedure.txt"
    f = plan.resolve(lock, procedure, pin)
    require(
        f["source"] == plan.EXAMPLE
        and f["selected"] == sorted(plan.menu_for(key, suite)["vectors"])
        and f["layout"] == key
        and dumps(loads((p / "settings.json").read_bytes()))
        == dumps(fixture.settings(key, True, f["selected"], suite)),
        "unrecognized example",
    )
    n = 0
    with (p / "commands.jsonl").open("rb") as stream:
        for row in model.commands(f, pin):
            require(stream.readline() == archive.line(row), "different serial sequence")
            n += 1
        require(not stream.read(1), "extra commands")
    result = archive.replay(
        lock, procedure, pin, p / "raw", (p / "digest.txt").read_text().strip()
    )
    require(
        archive.line(result) == (p / "analysis.json").read_bytes(), "changed analysis"
    )
    counts = Counter(e["event"][0] for e in result["events"])
    groups = f["profile"].get("groups")
    cases = len(groups or f["selected"])
    require(
        counts
        == {
            "sample": cases * 15,
            "guard": cases * 2,
            "before": 1,
            "after": 1,
            "null": 15,
        }
        and sum(counts.values()) == n
        and sum(1 for e in result["events"] if e["rail_minus_zero_pj"] is not None)
        == 15 * cases
        and sorted(result["summary"]) == f["selected"],
        "counts",
    )
    return {
        "source": plan.EXAMPLE,
        "layout": key,
        "menu": plan.binding(f),
        **({"suite": suite, "acquisitions": cases} if suite else {}),
        "events": n,
        "counts": counts,
        "registrations": len(f["selected"]),
        "scripted": Counter(v["status"] for v in result["summary"].values()),
        "sha256": {file: sha(p / file) for file in FILES},
        "end": result["final_digest"],
        "eligible_for_training": False,
        "hardware_observations": 0,
    }


def check(root, generate=False, shared=False):
    actual = {}
    if generate:
        root.mkdir(parents=True, exist_ok=False)
    if shared:
        for suite in compressed.MODES:
            if generate:
                fixture.exercise(root / suite, "mask", suite=suite)
            actual[suite] = audit(root, "mask", suite)
            print(suite, actual[suite]["events"], actual[suite]["end"], flush=True)
        return actual
    for key in plan.catalog.MODES:
        if generate:
            fixture.exercise(
                root / key, key, selected=sorted(plan.catalog.read(key)["vectors"])
            )
        actual[key] = audit(root, key)
        print(key, actual[key]["events"], actual[key]["end"], flush=True)
    return actual


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument(
        "--generate", action="store_true", help="Write a new offline experiment tree"
    )
    p.add_argument(
        "--shared", action="store_true", help="Check simultaneous multiplier suites"
    )
    options = p.parse_args()
    reference = SHARED if options.shared else EXPECTED
    require(
        archive.line(check(options.dest, options.generate, options.shared))
        == reference.read_bytes(),
        "rehearsal mismatch",
    )
