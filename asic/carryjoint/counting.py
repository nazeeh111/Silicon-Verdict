"""Exploratory counting argument after the bounded price search stopped."""

import argparse
import json
from itertools import combinations
from math import comb

from asic.carryspan import hybrid, verify_mixed
from manufacturing.records import digest, formatted, require

from . import capacity, certify, delivery, stage, trials

REVISION = "51c9c3490440c72762304f63b52298293fcb17ae"


def prove_omissions(lanes, p, b):
    """A tight lane forces every broadcast. Check complements as integer masks."""
    anchor = max(range(len(lanes)), key=lambda i: len(lanes[i]))
    choices = sorted(lanes[anchor])
    require(
        len(choices) == b + p and comb(len(choices), p) <= 200000,
        "unsupported instance",
    )
    bits = [sum(1 << x for x in lane) for lane in lanes]
    count = 0
    for deleted in combinations(choices, p):
        chosen = bits[anchor] ^ sum(1 << x for x in deleted)
        require(
            any((s & ~chosen).bit_count() > p for s in bits),
            "original construction failed",
        )
        count += 1
    require(count == comb(len(choices), p), "partial search")
    return {"lane": anchor, "candidates": count}


def count_frontier(lanes):
    table = []
    for p, (b, w) in enumerate(hybrid.lower(lanes)):
        extra = {}
        try:
            chosen = hybrid.realize(lanes, b, p)
        except ValueError as exc:
            if str(exc) != "lower bound not tight":
                raise
            extra["enumeration"] = prove_omissions(lanes, p, b)
            b += 1
            chosen = hybrid.realize(lanes, b, p)
            print("Separate counting proof", p, b, extra["enumeration"], flush=True)
        require(max(len(row - set(chosen)) for row in lanes) == p, "changed capacity")
        table.append(
            {
                "private": p,
                "broadcast": b,
                "chosen": chosen,
                "prices": list(w),
                "trials": b + p,
                "cost": b * (28 + 4 * len(lanes)) + p * (24 + 8 * len(lanes)),
                **extra,
            }
        )
    return table


def build(record=False):
    root = trials.ROOT / "60"
    raw = (root / "stopped.json").read_bytes()
    original = (root / "original.json").read_bytes()
    stop = json.loads(raw)
    require(
        stop["status"] == "incomplete"
        and stop["registered_schedule"] is None
        and stop["original_sha256"] == digest(original)
        and stop["registration"] == capacity.PROTOCOL,
        "missing stopping decision",
    )
    tables, _ = trials.summaries("60", record=False, raw=False, fetch=False)
    initial = json.loads(original)
    records = {}
    score = {
        "mixed": 0,
        "pure": 0,
        "transactions": 0,
        "certificates": 0,
        "three_credit": 0,
        "enumerated": 0,
    }
    for mode in trials.modes("60"):
        spec = trials.design(tables[mode], mode)
        item = hybrid.solve(mode, spec, construct=count_frontier)
        previous = initial["layouts"][mode]
        if previous["status"] == "certified":
            require(
                digest(formatted(item["transactions"])) == previous["commands_sha256"],
                "changed working schedule",
            )
        clocks, tx, bounds = verify_mixed.verify_sample(
            (mode, item), spec, tables[mode], enumeration=certify.enumerate_subsets
        )
        score["mixed"] += clocks
        score["transactions"] += tx
        score["certificates"] += bounds
        for sign, data in item["analysis"].items():
            score["pure"] += data["pure_cost"]
            for entry in data["frontier"]:
                if "enumeration" not in entry:
                    continue
                require(
                    (mode, sign, entry["private"])
                    == (stop["failed_mode"], stop["failed_sign"], stop["private"]),
                    "scope",
                )
                score["enumerated"] += 1
        records[mode] = {**item, "timing": spec["timing"]}
    require(score["enumerated"] == 1, "unexpected number of failures")
    book = formatted(
        {
            "schema": "sv-joint-exploratory-1",
            "density_percent": 60,
            "physical": False,
            "approved": False,
            "revision": REVISION,
            "registration": delivery.LOCK,
            "plan": capacity.PROTOCOL,
            "after_stop": digest((stage.HERE / "after-stop.md").read_bytes()),
            "original": digest(original),
            "stopped": digest(raw),
            "method": hybrid.PLAN,
            "layouts": records,
            "cost": score,
        }
    )
    trials.put(root / certify.filename("60"), book, record)
    print("Exploratory", digest(book), score)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    build(**vars(cli.parse_args()))
