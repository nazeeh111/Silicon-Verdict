"""Try the registered bounded extension only where the original proof failed."""

import argparse
import json
from itertools import product

from asic.carryspan import hybrid, verify_mixed
from manufacturing.records import digest, formatted, require

from . import delivery, stage, trials

PROTOCOL = "a226129a6f96a8ff8284c1735b5b727999d4e208c6b0e7bb8214cdd6b841724b"
REVISION = "eebc6b26284d7b3f6d1e9bc289048e73f9283b6b"


def capped(masks, prices):
    # Count each bit once for each of the first three credits it earns.
    one = two = three = 0
    for group, w in zip(masks, prices, strict=True):
        if not w:
            continue
        if w == 3:
            three |= group
        elif w == 2:
            three |= one & group
        else:
            three |= two & group
        two |= group if w >= 2 else one & group
        one |= group
    return one.bit_count() + two.bit_count() + three.bit_count()


def price(lanes, budgets):
    """First maximizing vector for the integer lower bound on each failed budget."""
    if not budgets:
        return {}
    masks = [sum(1 << k for k in lane) for lane in lanes]
    result = {p: (-1, ()) for p in budgets}
    for weights in product(range(4), repeat=len(lanes)):
        charge = capped(masks, weights)
        slope = sum(weights)
        for p in budgets:
            low = (charge - p * slope + 2) // 3
            if low > result[p][0]:
                result[p] = (low, weights)
    return result


def extended(lanes, missing):
    n = len(lanes)
    extra = price(lanes, missing)
    points = []
    for p, (original, old_prices) in enumerate(hybrid.lower(lanes)):
        unit = 3 if p in extra else 2
        b, weights = extra.get(p, (original, old_prices))
        require(unit == 2 or b > original, "unresolved lower bound")
        chosen = hybrid.realize(lanes, b, p)
        require(max(len(row - set(chosen)) for row in lanes) == p, "capacity witness")
        points.append(
            {
                "private": p,
                "broadcast": b,
                "trials": b + p,
                "cost": b * (28 + 4 * n) + p * (24 + 8 * n),
                "prices": list(weights),
                "chosen": chosen,
                **({"unit": 3} if unit == 3 else {}),
            }
        )
    return points


def solve(mode, proposal, initial):
    # Look up gaps by the actual lane sets. No placement or path distances enter the objective.
    def encode(rows):
        return tuple(tuple(sorted(v)) for v in rows)

    needs = {}
    for sign, entry in initial["signs"].items():
        lanes = hybrid.required(proposal["signs"][sign])
        require(encode(lanes) == encode(entry["lanes"]), "different demand set")
        needs[encode(lanes)] = [v["private"] for v in entry["uncertified"]]

    def construct(lanes):
        return extended(lanes, needs[encode(lanes)])

    result = hybrid.solve(mode, proposal, construct=construct)
    if initial["status"] == "certified":
        require(
            digest(formatted(result["transactions"])) == initial["commands_sha256"],
            "unnecessary schedule change",
        )
    return result


def freeze(density, tables, original):
    require(
        digest((stage.HERE / "capacity.md").read_bytes()) == PROTOCOL, "revised plan"
    )
    layouts = {}
    metrics = {
        "mixed": 0,
        "pure": 0,
        "transactions": 0,
        "certificates": 0,
        "three_credit": 0,
    }
    for mode in trials.modes(density):
        sample = tables[mode]
        proposal = trials.design(sample, mode)
        initial = original["layouts"][mode]
        record = solve(mode, proposal, initial)
        cost, tx, certs = verify_mixed.verify_sample(
            (mode, record), proposal, sample, extended=True
        )
        needed = 0
        for sign, block in record["analysis"].items():
            applied = [
                p for p, entry in enumerate(block["frontier"]) if entry.get("unit") == 3
            ]
            require(
                applied
                == [r["private"] for r in initial["signs"][sign]["uncertified"]],
                "scope changed",
            )
            needed += len(applied)
        metrics["three_credit"] += needed
        metrics["mixed"] += cost
        metrics["pure"] += sum(k["pure_cost"] for k in record["analysis"].values())
        metrics["transactions"] += tx
        metrics["certificates"] += certs
        layouts[mode] = {**record, "timing": proposal["timing"]}
    return {
        "schema": "sv-joint-inputs-1",
        "density_percent": int(density),
        "registration": delivery.LOCK,
        "original": digest(formatted(original)),
        "plan": PROTOCOL,
        "revision": REVISION,
        "method": hybrid.PLAN,
        "physical": False,
        "approved": False,
        "layouts": layouts,
        "cost": metrics,
    }


def read(density, record=False):
    root = trials.ROOT / density
    sample, _ = trials.summaries(density, record=False, raw=False, fetch=False)
    original = trials.baseline(density, sample)
    trials.put(root / "original.json", formatted(original))
    doc = freeze(density, sample, original)
    raw = formatted(doc)
    trials.put(root / "trial-book.json", raw, record)
    print("Assignment", density, digest(raw), doc["cost"])
    return json.loads(raw)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("density", choices=trials.RUNS)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    read(**vars(cli.parse_args()))
