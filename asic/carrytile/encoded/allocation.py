"""Maximize worst-case capture visibility under a budget of invertible lane bits.

For fixed targets the adversary chooses one changing index per lane and carry
class. The adaptive case can use the actual operand. A lane can choose whether
to complement its own fixed subset *after* the target has been nominated.
"""

import argparse
from collections import Counter
from fractions import Fraction
from itertools import combinations_with_replacement, product
from math import factorial

from manufacturing.records import digest, formatted, require

from ..bypass.design import write
from . import bounds, mapping


def optimum(size, lanes, budget, adaptive=False):
    require(
        all(type(x) is int for x in (size, lanes, budget))
        and 1 <= size <= 256
        and 1 <= lanes <= 256
        and 0 <= budget <= size * lanes,
        "unsupported mask dimensions",
    )
    require(type(adaptive) is bool, "selection rule")
    q = budget // lanes
    r = size - q if adaptive else min(lanes, size - q)
    return 1 - Fraction(2, 3 << q) * (1 - Fraction(1, 4**r))


def required(size, lanes, probability, adaptive=False):
    require(
        type(probability) is Fraction and 0 <= probability <= 1, "exact probability"
    )
    return next(
        q * lanes
        for q in range(size + 1)
        if optimum(size, lanes, q * lanes, adaptive) >= probability
    )


def census(size, lanes):
    """Exhaust nonlinear target choices on small words without using the formula.

    A target pair can demand the same index more than once. Build *sets* of
    unsatisfied positions from all legal choices. The actual count is the
    number of Q values matching the required initial bits at those positions.
    """
    require(1 <= size <= 4 and 1 <= lanes <= 4, "small exhaustive check")
    n = 1 << size
    # Compute conditional success counts from raw sums, for each bit set, by
    # grouping every actual input, including overflow and two final tail cases.
    populations = {}
    for a, q, c in product(range(n), range(n), (0, 1)):
        before, after = (a + q + c) % n, (a + q + 1 - c) % n
        changed = before ^ after
        possible = tuple(1 << i for i in range(size) if (changed >> i) & 1)
        row = populations.setdefault((c, changed), [possible, Counter()])
        row[1][(q ^ after) & changed] += 1
    lookup = {}
    # The two starts and the two lengths that change every bit have
    # identical possible positions. Retain their multiplicities.
    for (_, changed), (possible, hist) in populations.items():
        counts = lookup.setdefault(possible, [0] * n)
        for demand in range(n):
            if not demand & ~changed:
                counts[demand] += sum(
                    freq for ok, freq in hist.items() if ok & demand == demand
                )
    best = [[0, 0] for _ in range(size * lanes + 1)]
    count = 0
    for masks in combinations_with_replacement(range(n), lanes):
        cost = sum(mask.bit_count() for mask in masks)
        copies = factorial(lanes)
        for times in Counter(masks).values():
            copies //= factorial(times)
        count += copies
        fixed = adaptive = 0
        for possible, counts in lookup.items():
            demands = {0}
            union = 0
            for mask in masks:
                options = {v & ~mask for v in possible}
                demands = {s | q for q in options for s in demands}
                for choice in options:
                    union |= choice
            fixed += min(counts[choice] for choice in demands)
            adaptive += counts[union]
        best[cost] = [
            max(observed, historical)
            for observed, historical in zip((fixed, adaptive), best[cost], strict=True)
        ]
    require(count == n**lanes, "missing allocations")
    for cost, row in enumerate(best):
        for i, success in enumerate(row):
            require(
                Fraction(success, 2 * n * n) == optimum(size, lanes, cost, bool(i)),
                "small-word optimum disagrees",
            )
    return count


def rotations(size, masks, k):
    """Construct a worst-case set of fixed targets for the budget upper bound."""
    lanes = len(masks)
    require(
        0 <= k <= size and lanes > 0 and all(0 <= m < 1 << size for m in masks),
        "mask value",
    )
    q = sum(m.bit_count() for m in masks) // lanes
    positions = min(k + 1, size)
    for j in range(q):
        if any(not ((mask >> j) & 1) for mask in masks):
            return [j if j < positions else 0] * lanes
    r = min(lanes, max(0, positions - q))
    for start in range(lanes):
        if all(not ((masks[(start + i) % lanes] >> (q + i)) & 1) for i in range(r)):
            result = [0] * lanes
            for i in range(r):
                result[(start + i) % lanes] = q + i
            return result
    raise AssertionError("the residual taps blocked every disjoint assignment")


def summary():
    total = 0
    for n, m in product(range(1, 5), repeat=2):
        total += census(n, m)
    for w in range(33):
        require(
            optimum(32, 2, 2 * w) == bounds.fixed(w)
            and optimum(32, 2, 2 * w, True) == bounds.adaptive(w),
            "two-lane consistency",
        )
    target = bounds.THRESHOLD
    return formatted(
        {
            "schema": "sv-inversion-budget-1",
            "decision": "HOLD",
            "approved": False,
            "physical": False,
            "evidence": "finite_enumeration",
            "checked_ordered_allocations": total,
            "size": 32,
            "threshold": str(target),
            "fixed_minimum": {str(m): required(32, m, target) for m in range(1, 9)},
            "adaptive_minimum": {
                str(m): required(32, m, target, True) for m in range(1, 9)
            },
            "near_threshold": [
                {
                    "lanes": m,
                    "budget": m * q,
                    "width": q,
                    "fixed": str(optimum(32, m, m * q)),
                    "adaptive": str(optimum(32, m, m * q, True)),
                }
                for m, q in product((1, 2, 3, 4), (6, 7, 8))
            ],
        }
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    raw = summary()
    if args.record:
        write(mapping.RECORDS, {"allocations.json": raw})
    require(
        (mapping.RECORDS / "allocations.json").read_bytes() == raw, "allocation record"
    )
    print("Verified all mask allocations at widths and lane counts 1..4.", digest(raw))
    print(
        "Minimum protected positions at 99.5% for 1, 2, 3 and 4 fixed targets:",
        [required(32, m, bounds.THRESHOLD) for m in range(1, 5)],
    )
