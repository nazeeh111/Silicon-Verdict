"""Certifying mixed broadcast/private ASIC input schedules for signed endpoint tests.

Assign integer weights 0,1,2 to the lanes. A class covered by broadcast can
earn at most two credits. Unbroadcast classes must fit in the per-lane private
budget. A two-credit certificate is sufficient for each observed frontier.
Other designs can require stronger proofs. Fail closed in that case.
"""

import argparse
import json
from itertools import product

from manufacturing.records import digest, formatted, require

from . import schedule, stage, stimulus

PLAN = "9329c0777855424a221e3514a34e82ecaf967caa277f6c2c26aeca7f56325f1c"
ROOT = schedule.ROOT / "mixed"
OUTPUT = ROOT / "trial-book.json"


def required(signed):
    """Resolve the lower-bit requirements into exact first-zero classes."""
    result = [set() for _ in signed["private"]["q"][0]]
    for col in signed["classes"].values():
        require(len(col) == 32 * len(result), "case count")
        for i, (bits, prefix) in enumerate(col):
            require(
                bits == i % 32 + 1
                and prefix in ((1 << (bits - 1)) - 1, (1 << bits) - 1),
                "signed mask",
            )
            if prefix == (1 << (bits - 1)) - 1:
                result[i // 32].add(bits - 1)
            elif bits == 32:
                result[i // 32].add(bits)
    require(all(row & {31, 32} for row in result), "missing high bit")
    return result


def lower(lanes):
    """All capacity bounds from three weights per lane. No optimization library."""
    width = max(map(len, lanes))
    bits = [sum(1 << x for x in lane) for lane in lanes]
    best = [(-1, ()) for _ in range(width + 1)]
    for prices in product((0, 1, 2), repeat=len(lanes)):
        if not any(prices):
            continue
        first = second = 0
        for w, mask in zip(prices, bits, strict=True):
            if w:
                second |= mask if w == 2 else first & mask
                first |= mask
        value = first.bit_count() + second.bit_count()
        slope = sum(prices)
        for p in range(width + 1):
            b = (value - p * slope + 1) // 2
            if b > best[p][0]:
                best[p] = (b, prices)
    require(best[-1][0] == 0, "capacity lower limit")
    return best


def realize(lanes, size, capacity):
    """Find a matching upper witness. Never return an unproved minimum."""
    keys = sorted(set.union(*lanes), key=lambda k: (-sum(k in x for x in lanes), k))
    support = [{i for i, lane in enumerate(lanes) if k in lane} for k in keys]
    deficit = [max(0, len(row) - capacity) for row in lanes]
    left = [None] * (len(keys) + 1)
    left[-1] = [0] * len(lanes)
    for j in reversed(range(len(keys))):
        left[j] = [k + int(i in support[j]) for i, k in enumerate(left[j + 1])]

    def find(pos, slots, need):
        if not any(need):
            return []
        if slots < max(need) or any(
            a > b for a, b in zip(need, left[pos], strict=True)
        ):
            return None
        # Every selected word can cover at most one demand per active lane.
        values = sorted(
            (sum(need[i] > 0 for i in owners) for owners in support[pos:]), reverse=True
        )
        if sum(values[:slots]) < sum(need):
            return None
        next_need = [max(0, n - int(k in support[pos])) for k, n in enumerate(need)]
        if next_need != need:
            row = find(pos + 1, slots - 1, next_need)
            if row is not None:
                return [keys[pos], *row]
        return find(pos + 1, slots, need)

    chosen = find(0, size, deficit)
    require(chosen is not None and len(chosen) == size, "lower bound not tight")
    return sorted(chosen)


def envelope(points):
    """Integer intervals of optimality for clocks + overhead * transactions."""
    result = []
    for idx, item in enumerate(points):
        low, high = 0, None
        slope = item["trials"]
        for other in points:
            distance = other["trials"] - slope
            start = item["cost"] - other["cost"]
            if distance > 0:
                low = max(low, -(-start // distance))
            elif distance < 0:
                stop = start // distance
                high = stop if high is None else min(high, stop)
            elif start > 0:
                high = -1
        if high is None or low <= high:
            result.append({"index": idx, "min": low, "max": high})
    require(
        result
        and any(r["min"] == 0 for r in result)
        and any(r["max"] is None for r in result),
        "incomplete scalar domain",
    )
    return result


def frontier(lanes):
    n = len(lanes)
    require(1 <= n <= 8 and all(lanes), "lane count")
    points = []
    for p, (b, prices) in enumerate(lower(lanes)):
        selected = realize(lanes, b, p)
        require(
            max(len(lane - set(selected)) for lane in lanes) == p,
            "counterexample to cost frontier",
        )
        points.append(
            {
                "private": p,
                "broadcast": b,
                "trials": b + p,
                "cost": b * (28 + 4 * n) + p * (24 + 8 * n),
                "prices": list(prices),
                "chosen": selected,
            }
        )
    return points


def example(lanes, point):
    public = point["chosen"]
    remaining = [sorted(lane - set(public)) for lane in lanes]

    def word(j):
        return (1 << j) - 1

    common = [[word(k)] * len(lanes) for k in public]
    private = [
        [
            word(row[i] if i < len(row) else min(lanes[j]))
            for j, row in enumerate(remaining)
        ]
        for i in range(point["private"])
    ]
    require(len(common) + len(private) == point["trials"], "missing trial")
    return {"broadcast": {"q": common}, "private": {"q": private}}


def solve(mode, spec, *, construct=frontier):
    signs = {}
    summary = {}
    total = 0
    for sign, cols in spec["signs"].items():
        lanes = required(cols)
        points = construct(lanes)
        ranges = envelope(points)
        # The present scalar costs give exactly one optimum at every overhead.
        require(
            len(ranges) == 1 and ranges[0]["min"] == 0 and ranges[0]["max"] is None,
            "multiple scalar optima, replay every tied policy before using",
        )
        item = points[ranges[0]["index"]]
        signs[sign] = {
            "settings": cols["settings"],
            "initial_carry": cols["initial_carry"],
            "a": cols["a"],
            **example(lanes, item),
        }
        require(
            points[0]["trials"] == cols["broadcast"]["count"]
            and points[-1]["trials"] == cols["private"]["count"],
            "pure bounds",
        )
        summary[sign] = {
            "lanes": [sorted(r) for r in lanes],
            "frontier": points,
            "optima": ranges,
            "pure_cost": 2 * min(points[0]["cost"], points[-1]["cost"]),
            "mixed_cost": 2 * item["cost"],
            "trials": item["trials"],
        }
        total += 2 * item["cost"]
        print(
            mode,
            sign,
            "private",
            item["private"],
            "broadcast",
            item["broadcast"],
            "clocks",
            2 * item["cost"],
            "pure",
            summary[sign]["pure_cost"],
            flush=True,
        )
    commands = schedule.commands(signs)
    n = 4 if spec["group"] == "span" else 8
    require(
        total
        == sum(
            3 + len(bytes.fromhex(t["command_data"])) // 2 + 4 * n + 11
            for t in commands
        ),
        "edge accounting",
    )
    return {
        "signs": signs,
        "analysis": summary,
        "group": spec["group"],
        "transactions": commands,
        "electrical_exclusion": spec["electrical_exclusion"],
    }


def book():
    require(
        digest((stage.HERE / "mix-plan.md").read_bytes()) == PLAN, "unregistered cost"
    )
    return {
        "schema": "sv-mixed-carry-1",
        "approved": False,
        "physical": False,
        "prospective": False,
        "plan": PLAN,
        "source": stimulus.LOCK,
        "layouts": {
            mode: solve(mode, spec) for mode, spec in stimulus.trials().items()
        },
    }


def read(record=False):
    trial = book()
    if record:
        ROOT.mkdir(exist_ok=True, parents=True)
        with OUTPUT.open("xb") as out:
            out.write(formatted(trial))
    body = OUTPUT.read_bytes()
    require(body == formatted(trial), "different optimizer output")
    print("Verified trial book", digest(body))
    return json.loads(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    read(**vars(parser.parse_args()))
