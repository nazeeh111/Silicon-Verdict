"""Sharp bounds over two rectangular sets of four periods, with ties.

Inputs are positive, closed, integer femtosecond intervals. Periods inside
the intervals can be real. Enumeration is over weak orders, not time samples.
"""

from fractions import Fraction
from functools import lru_cache
from itertools import combinations, product
from math import ceil, floor

from ..fourway.catalog import NAMES
from ..model import require

I = tuple(range(len(NAMES)))
PAIRS = tuple(combinations(I, 2))
ORDERS = tuple(row for row in product(I, repeat=4) if len(set(row)) == 1 + max(row))


def signs(row):
    return tuple((row[i] > row[j]) - (row[i] < row[j]) for i, j in PAIRS)


SIGNS = {o: signs(o) for o in ORDERS}


def fs_box(bounds):
    """Enclose previously outward-rounded binary64 picoseconds in whole fs."""
    require(set(bounds) == set(NAMES), "missing program")
    if any(v is None for v in bounds.values()):
        return None
    result = []
    for name in NAMES:
        a, b = bounds[name]
        require(
            type(a) in (int, float) and type(b) in (int, float) and 0 < a <= b,
            "period order",
        )
        result.append((floor(Fraction(a) * 1000), ceil(Fraction(b) * 1000)))
    return tuple(result)


def validate(box):
    require(
        len(box) == 4
        and all(type(a) is int and type(b) is int and 0 < a <= b for a, b in box),
        "four finite positive period intervals in fs required",
    )


def witness(box, ranks):
    """Place tied groups at their earliest feasible times, in quarter fs."""
    previous = None
    times = []
    for k in range(max(ranks) + 1):
        block = [box[i] for i in I if ranks[i] == k]
        start = 4 * max(a for a, _ in block)
        if previous is not None:
            start = max(start, previous + 1)
        if start > 4 * min(b for _, b in block):
            return None
        times.append(start)
        previous = start
    return tuple(times[k] for k in ranks)


@lru_cache(maxsize=8192)
def feasible(box):
    validate(box)
    return tuple(o for o in ORDERS if witness(box, o) is not None)


def leader(order):
    return order.index(0) if order.count(0) == 1 else None


def winner_change(first, second):
    a, b = map(leader, (first, second))
    if a is None or b is None:
        return "tie"
    return "same" if a == b else "switch"


@lru_cache(maxsize=4096)
def compare_orders(left, right):
    """Keep *jointly possible* counts, not just the marginal sign limits."""
    evidence = {}
    classifications = set()
    always, ever = set(range(6)), set()
    for a, b in product(left, right):
        changes = {
            j
            for j, (u, v) in enumerate(zip(SIGNS[a], SIGNS[b], strict=True))
            if u * v < 0
        }
        evidence.setdefault(len(changes), (a, b))
        always.intersection_update(changes)
        ever.update(changes)
        classifications.add(winner_change(a, b))
    require(evidence, "infeasible period intervals")
    return (
        tuple(sorted(evidence.items())),
        tuple(sorted(classifications)),
        tuple(sorted(always)),
        tuple(sorted(ever)),
    )


def loss(matrix):
    """Combined excess across assignments of the best shared implementation."""
    a, b = matrix
    return min(u + v for u, v in zip(a, b, strict=True)) - min(a) - min(b)


def gaps(boxes):
    """Find endpoints and attaining matrices for the price of one common choice."""
    # Raising every period to at least the smallest upper endpoint makes
    # every individual regret as small as possible simultaneously.
    low = []
    candidates = []
    for box in boxes:
        ceiling = min(b for _, b in box)
        low.append(tuple(max(x, ceiling) for x, _ in box))
        # Given any winning index i, lower its period and raise all others.
        # Each regret is weakly larger. Enumerate every possible winner.
        candidates.append(
            [
                tuple(a if i == j else b for j, (a, b) in enumerate(box))
                for i in I
                if box[i][0] <= ceiling
            ]
        )
    high = max(product(*candidates), key=loss)
    return tuple(low), high


def fixed_regret(box, i):
    """Excess of the specified method, allowing a tie and excluding itself."""
    return [max(0, box[i][k] - min(box[j][1 - k] for j in I if j != i)) for k in (0, 1)]


def compare(a, b, *, certificates=True):
    boxes = (a, b)
    left, right = (feasible(x) for x in boxes)
    joint, leaders, always, ever = compare_orders(left, right)
    witnesses = gaps(boxes)
    output = {
        "orders": [len(left), len(right)],
        "winner_change": list(leaders),
        "strict_reversal_counts": [k for k, _ in joint],
        "pairwise_limits": [len(always), len(ever)],
        "forced_pairs": [[NAMES[i] for i in PAIRS[j]] for j in always],
        "possible_pairs": [[NAMES[i] for i in PAIRS[j]] for j in ever],
        "best_common_total_excess_fs": list(map(loss, witnesses)),
        "fixed_total_excess_fs": {
            name: [
                sum(z) for z in zip(fixed_regret(a, i), fixed_regret(b, i), strict=True)
            ]
            for i, name in enumerate(NAMES)
        },
    }
    if certificates:
        output["programs"] = list(NAMES)
        output["cost_witness_fs"] = [[list(row) for row in w] for w in witnesses]
        output["reversal_witness_quarter_fs"] = {
            str(k): [
                list(witness(x, ranks)) for x, ranks in zip(boxes, orders, strict=True)
            ]
            for k, orders in joint
        }
    return output
