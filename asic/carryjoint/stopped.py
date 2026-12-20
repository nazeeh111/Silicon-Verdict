"""Replay the registered stopping rule. No mixed schedule is issued for this test."""

import argparse
import json
from itertools import product

from manufacturing.records import digest, formatted, require

from . import capacity, trials

ORIGINAL = "5d8d2ec58a368172838304b75b62b330f6a6276c2c4e76ae3ff787e20da8d9f3"


def scalar(sets, p, d):
    edges = [[i for i, lane in enumerate(sets) if x in lane] for x in set.union(*sets)]
    best = -1
    value = None
    for w in product(range(d + 1), repeat=len(sets)):
        total = sum(min(d, sum(w[j] for j in row)) for row in edges)
        bound = (total - p * sum(w) + d - 1) // d
        if bound > best:
            best = bound
            value = {"prices": list(w), "total": total, "slope": sum(w)}
    return {"unit": d, "vectors": (d + 1) ** len(sets), "maximum": best, **value}


def check(record=False):
    root = trials.ROOT / "60"
    baseline = (root / "original.json").read_bytes()
    require(
        digest(baseline) == ORIGINAL and not json.loads(baseline)["complete"],
        "original failure",
    )
    original = json.loads(baseline)
    tables, _ = trials.summaries("60", record=False, raw=False, fetch=False)
    require(formatted(trials.baseline("60", tables)) == baseline, "different gap")
    bad = [
        (mode, sign, gap["private"])
        for mode, row in original["layouts"].items()
        for sign, section in row["signs"].items()
        for gap in section["uncertified"]
    ]
    require(bad == [("carryflipjoint60", "rise", 6)], "unexpected failure set")
    mode, sign, p = bad[0]
    lanes = [set(v) for v in original["layouts"][mode]["signs"][sign]["lanes"]]
    attempts = [scalar(lanes, p, d) for d in (2, 3)]
    require(
        [entry["maximum"] for entry in attempts] == [19, 19], "price search changed"
    )
    try:
        capacity.freeze("60", tables, original)
    except ValueError as exc:
        require(str(exc) == "unresolved lower bound", "other failure")
    else:
        raise AssertionError("forecast outcome changed")
    result = {
        "schema": "sv-joint-stop-1",
        "approved": False,
        "physical": False,
        "registration": capacity.PROTOCOL,
        "revision": capacity.REVISION,
        "original_sha256": digest(baseline),
        "status": "incomplete",
        "layouts": sorted(original["layouts"]),
        "failed_mode": mode,
        "failed_sign": sign,
        "private": p,
        "attempts": attempts,
        "registered_schedule": None,
        "registered_savings": None,
        "budgets": sum(
            entry["budgets"]
            for row in original["layouts"].values()
            for entry in row["signs"].values()
        ),
    }
    trials.put(root / "stopped.json", formatted(result), record)
    print("Verified the stopping decision", result["budgets"], attempts, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    check(**vars(cli.parse_args()))
