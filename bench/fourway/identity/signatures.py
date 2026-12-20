"""Identify which enable controls each lane, including two constant alternatives."""

import argparse
from collections import Counter
from functools import lru_cache
from itertools import combinations, groupby, permutations
from math import comb
from pathlib import Path

from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
PLAN = "058b7416cf7fdaf93660e5471403084329cc1821f3abb7c15902897fa8c06750"
PIN = "29dfffdaf690dd93c7eb0ee9084a3a47b8390b86"
NAMES = ("direct", "signed", "binary", "skew", "hold", "update")
BALANCED = tuple(m for m in range(16) if m.bit_count() == 2)
NEED = 4
ALPHABET = (2, 28)


def columns(masks):
    require(
        type(masks) is tuple
        and masks
        and all(type(m) is int and 0 <= m < 16 for m in masks),
        "invalid masks",
    )
    return _columns(masks)


@lru_cache(maxsize=64)
def _columns(masks):
    return tuple(
        tuple(ALPHABET[(m >> bit) & 1] for m in masks) for bit in range(4)
    ) + tuple((v,) * len(masks) for v in ALPHABET)


def distance(a, b):
    return sum(x != y for x, y in zip(a, b, strict=True))


def quality(masks):
    cols = columns(masks)
    return {
        "masks": masks,
        "distinct_masks": len(set(masks)),
        "distance": min(distance(a, b) for a, b in combinations(cols, 2)),
        "method_weights": [c.count(28) for c in cols[:4]],
        "distinct_signatures": len(set(cols)),
    }


def longest(masks):
    return max(
        sum(1 for _ in run)
        for i in range(4)
        for _, run in groupby(m >> i & 1 for m in masks)
    )


def optimize():
    # Six distinct balanced masks is the largest possible repertoire. Each
    # appears at least once, giving each method weight three. To have four of
    # each, the remaining two masks must be a complementary pair.
    winners = {}
    runs = Counter()
    for a, b in combinations(BALANCED, 2):
        if a ^ b != 15:
            continue
        bucket = BALANCED + (a, b)
        check = quality(bucket)
        require(
            check["method_weights"] == [4] * 4 and check["distance"] >= NEED,
            "invalid inventory",
        )
        orders = set(permutations(bucket))
        require(len(orders) == 10080, "missing schedules")
        for order in orders:
            run = longest(order)
            runs[run] += 1
            winners[run] = min(order, winners.get(run, order))
    require(sum(runs.values()) == 30240, "different search space")
    return winners[min(runs)], {str(n): runs[n] for n in sorted(runs)}


def decode(masks, data):
    """Unique diagnostic within one erased entry and one substitution.

    The caller retains every failed challenge. A decoded label alone can
    never validate data or identify an arithmetic netlist.
    """
    require(type(data) in (list, tuple) and len(data) == len(masks), "scan length")
    require(all(v is None or type(v) is int and 0 <= v <= 255 for v in data), "nonbyte")
    if data.count(None) > 1:
        return None
    matches = []
    for name, word in zip(NAMES, columns(masks), strict=True):
        errors = sum(x != y and y is not None for x, y in zip(word, data, strict=True))
        if errors <= 1:
            matches.append((name, errors, data.count(None)))
    return matches[0] if len(matches) == 1 else None


def stress(masks):
    # A wrong byte is either the opposite symbol or one of 254 other
    # values. Enumerate all 255 explicitly, including both end values.
    total = 0
    for name, word in zip(NAMES, columns(masks), strict=True):
        for erased in [None, *range(len(masks))]:
            data = list(word)
            if erased is not None:
                data[erased] = None
            gap = int(erased is not None)
            require(decode(masks, data) == (name, 0, gap), "erasure")
            total += 1
            for pos in range(len(masks)):
                if pos == erased:
                    continue
                for byte in range(256):
                    if byte == word[pos]:
                        continue
                    data[pos] = byte
                    require(decode(masks, data) == (name, 1, gap), "substitution")
                    total += 1
                data[pos] = word[pos]
    n = len(masks)
    require(total == 6 * (n + 1 + 255 * (n + n * (n - 1))), "adversarial case count")
    return total


def calculate():
    require(
        digest((HERE / "plan.md").read_bytes()) == PLAN, "different diagnostic plan"
    )
    result, hist = optimize()
    best = quality(result)
    require(
        len(result) == 2 * NEED
        and best["distance"] == NEED
        and best["distinct_masks"] == 6,
        "gap",
    )
    pairs = []
    for (i, a), (j, b) in combinations(enumerate(columns(result)), 2):
        pairs.append([NAMES[i], NAMES[j], distance(a, b)])
    require(len(pairs) == comb(6, 2), "all pairs")
    return {
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "plan": PIN,
        "updates": [2, 3, 28, 141],
        "minimum": 8,
        "unresolved": 0,
        "fixed_reference_packets": 1,
        "distances": pairs,
        "linear_runs": hist,
        "worst_run": longest(result),
        "reader": best,
        "controls": {
            "all_enabled": quality((15,)),
            "individual_enables": quality((1, 2, 4, 8)),
            "all_masks": quality(tuple(range(16))),
        },
        "words": dict(zip(NAMES, columns(result), strict=True)),
        "diagnoses": stress(result),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    report = calculate()
    data = formatted(report)
    snapshot = HERE / "schedule.json"
    if args.record:
        with snapshot.open("xb") as stream:
            stream.write(data)
    require(snapshot.read_bytes() == data, "changed diagnostic")
    print(
        digest(data),
        report["reader"],
        report["linear_runs"],
        report["diagnoses"],
        "HOLD",
    )


if __name__ == "__main__":
    main()
