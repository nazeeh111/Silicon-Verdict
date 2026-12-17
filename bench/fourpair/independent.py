"""Independent ordinal feasibility and vertex checks on four-period boxes."""

from functools import lru_cache
from itertools import combinations, permutations, product

from ..fourway.catalog import NAMES
from ..model import require

I = range(4)
PAIRS = tuple(combinations(I, 2))


def orders():
    # Every set partition with ordered blocks is a permutation with cuts.
    out = set()
    for p in permutations(I):
        for gaps in product((0, 1), repeat=3):
            row = [0] * 4
            for k, index in enumerate(p):
                row[index] = sum(gaps[:k])
            out.add(tuple(row))
    require(len(out) == 75, "weak order count")
    return tuple(sorted(out))


PATTERNS = orders()


def compatible(order, box):
    # Pairwise *feasibility constraints on one proposed total preorder*.
    # They include intersection inside a tied class. All earlier lower
    # endpoints must be strictly less than every later upper endpoint.
    return all(
        x > y or (a <= b if x == y else a < b)
        for x, (a, _) in zip(order, box, strict=True)
        for y, (_, b) in zip(order, box, strict=True)
    )


@lru_cache(maxsize=16384)
def allowed(box):
    return tuple(r for r in PATTERNS if compatible(r, box))


def reversals(left, right):
    return frozenset(
        (i, j) for i, j in PAIRS if (left[i] - left[j]) * (right[i] - right[j]) < 0
    )


@lru_cache(maxsize=8192)
def ordinal(left, right):
    possible = set()
    forced = set(PAIRS)
    counts = set()
    switches = set()
    for a, b in product(left, right):
        changed = reversals(a, b)
        possible.update(changed)
        forced.intersection_update(changed)
        counts.add(len(changed))
        if a.count(0) > 1 or b.count(0) > 1:
            switches.add("tie")
        else:
            switches.add("switch" if a.index(0) != b.index(0) else "same")

    def names(pairs):
        return [[NAMES[i], NAMES[j]] for i, j in sorted(pairs)]

    return {
        "orders": [len(left), len(right)],
        "winner_change": sorted(switches),
        "strict_reversal_counts": sorted(counts),
        "pairwise_limits": [len(forced), len(possible)],
        "forced_pairs": names(forced),
        "possible_pairs": names(possible),
    }


def charges(first, second):
    return tuple(
        x - min(first) + y - min(second) for x, y in zip(first, second, strict=True)
    )


@lru_cache(maxsize=8192)
def vertices(first, second):
    # Common-choice extrema and fixed-method extrema each have a vertex
    # witness. Scan all 2^8 choices instead of selecting the active minima.
    matrix = [charges(a, b) for a, b in product(product(*first), product(*second))]
    avoid = [min(x) for x in matrix]
    return {
        "best_common_total_excess_fs": [min(avoid), max(avoid)],
        "fixed_total_excess_fs": {
            name: [min(z), max(z)]
            for name, z in zip(NAMES, zip(*matrix, strict=True), strict=True)
        },
    }


def verify(first, second, report):
    cases = (first, second)
    expected = {**ordinal(allowed(first), allowed(second)), **vertices(first, second)}
    require(all(report[k] == v for k, v in expected.items()), "incorrect joint bounds")
    if "programs" not in report:
        require(set(report) == set(expected), "unexpected report")
        return
    require(report["programs"] == list(NAMES), "program order")

    def within(rows, scale):
        return all(
            lo * scale <= x <= hi * scale
            for limits, values in zip(cases, rows, strict=True)
            for (lo, hi), x in zip(limits, values, strict=True)
        )

    for table, amount in zip(
        report["cost_witness_fs"], expected["best_common_total_excess_fs"], strict=True
    ):
        require(within(table, 1) and min(charges(*table)) == amount, "cost witness")
    rank = report["reversal_witness_quarter_fs"]
    require(
        set(rank) == set(map(str, expected["strict_reversal_counts"])),
        "missing witnesses",
    )
    for key, table in rank.items():
        require(
            within(table, 4) and len(reversals(*table)) == int(key), "order witness"
        )
