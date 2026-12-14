"""Regenerate the entire synthetic archive, or check a previous rehearsal."""

import argparse
from collections import Counter
from pathlib import Path

from ..model import dumps, loads, require, sha
from . import archive, fixture, model, plan

EXPECTED = Path(__file__).with_name("rehearsal.json")
FILES = (
    "plan.json",
    "settings.json",
    "procedure.txt",
    "commands.jsonl",
    "raw/events.jsonl",
    "analysis.json",
)


def audit(root, key):
    p = root / key
    lock = p / "plan.json"
    pin = (p / "pin.txt").read_text().strip()
    procedure = p / "procedure.txt"
    f = plan.resolve(lock, procedure, pin)
    require(
        f["source"] == plan.EXAMPLE
        and f["selected"] == sorted(plan.catalog.read(key)["vectors"])
        and f["layout"] == key
        and dumps(loads((p / "settings.json").read_bytes()))
        == dumps(fixture.settings(key, True, f["selected"])),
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
    require(
        sum(counts.values()) == n and counts["sample"] == len(f["selected"]) * 15,
        "counts",
    )
    return {
        "source": plan.EXAMPLE,
        "layout": key,
        "menu": plan.catalog.PIN,
        "events": n,
        "counts": counts,
        "registrations": len(f["selected"]),
        "scripted": Counter(v["status"] for v in result["summary"].values()),
        "sha256": {file: sha(p / file) for file in FILES},
        "end": result["final_digest"],
        "eligible_for_training": False,
        "hardware_observations": 0,
    }


def check(root, generate=False):
    actual = {}
    if generate:
        root.mkdir(parents=True, exist_ok=False)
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
    options = p.parse_args()
    require(
        archive.line(check(options.dest, options.generate)) == EXPECTED.read_bytes(),
        "rehearsal mismatch",
    )
