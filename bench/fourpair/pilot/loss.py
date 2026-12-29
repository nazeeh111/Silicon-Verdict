"""Sharp differences of worst excess periods on a shared interval table."""

from itertools import product

from ...fourway.catalog import LAYOUTS, NAMES
from ...model import require

METHODS = tuple(range(4))
POLICIES = tuple(product(METHODS, repeat=2))
FIXED = tuple(i for i, p in enumerate(POLICIES) if p[0] == p[1])
SKEW = 15
LIMIT = 50_000  # fs, including equality
require(
    NAMES == ("direct", "signed", "binary", "skew")
    and LAYOUTS == ("four", "exchange4"),
    "the pilot uses the original four-way protocol",
)


def label(policy):
    return "/".join(NAMES[i] for i in POLICIES[policy])


def validate(boxes):
    require(
        boxes
        and all(
            len(t) == 2
            and type(t[0]) is int
            and t[0] in (0, 1)
            and len(t[1]) == 4
            and all(
                len(r) == 2 and all(type(x) is int for x in r) and 0 < r[0] <= r[1]
                for r in t[1]
            )
            for t in boxes
        ),
        "positive four-method period intervals in fs required",
    )


def regrets(costs):
    floor = min(costs)
    return tuple(c - floor for c in costs)


def limits(box):
    """Sharp minimum and maximum of x[j] - min(x) in one context."""
    lo, hi = zip(*box, strict=True)
    return [
        (max(0, lo[i] - min(hi)), max(0, hi[i] - min(lo[j] for j in METHODS if i != j)))
        for i in METHODS
    ]


def prepare(boxes):
    """Cache the context scores on the common table."""
    validate(boxes)
    low = [[0] * 4 for _ in range(2)]
    high = [[0] * 4 for _ in range(2)]
    active = []
    for arm, box in boxes:
        pairs = limits(box)
        for i, (a, b) in enumerate(pairs):
            low[arm][i] = max(low[arm][i], a)
            high[arm][i] = max(high[arm][i], b)
        active.append((arm, box, tuple(v for _, v in pairs)))
    bounds = [
        (max(low[0][a], low[1][b]), max(high[0][a], high[1][b])) for a, b in POLICIES
    ]
    return active, bounds


def differences(boxes):
    """Return all ordered upper differences and an attaining row index each.

    Fix a candidate context of the first policy. Raise its chosen score
    and lower the other three there. In every other context minimize the
    second policy's regret. Both inequalities used below attain together
    at the selected context. Tied contexts use the first maximizing index.
    """
    active, bounds = prepare(boxes)
    rows = []
    for opp, (a, b) in enumerate(POLICIES):
        floor = bounds[opp][0]
        per = [[(None, None) for _ in METHODS] for _ in LAYOUTS]
        for j, (arm, box, h) in enumerate(active):
            rival = (a, b)[arm]
            for chosen in METHODS:
                diff = 0 if chosen == rival else box[chosen][1] - box[rival][0]
                value = min(diff, h[chosen] - floor)
                old = per[arm][chosen][0]
                if old is None or value > old:
                    per[arm][chosen] = (value, j)
        column = []
        for x, y in POLICIES:
            # Select the larger context maximum with a deterministic tie break.
            candidates = [(v, -j) for v, j in (per[0][x], per[1][y]) if v is not None]
            value, negative = max(candidates)
            column.append((value, -negative))
        rows.append(column)
    return bounds, tuple(zip(*rows, strict=True))


def witness(boxes, chosen, rival, pivot):
    """Recover a whole simultaneous table from a one-index certificate."""
    require(type(pivot) is int and 0 <= pivot < len(boxes), "pivot does not exist")
    return [
        tuple(
            v[
                int(i == POLICIES[chosen][arm])
                if j == pivot
                else int(i != POLICIES[rival][arm])
            ]
            for i, v in enumerate(box)
        )
        for j, (arm, box) in enumerate(boxes)
    ]


def score(boxes, assignment, policy):
    costs = []
    for (arm, box), values in zip(boxes, assignment, strict=True):
        require(
            all(lo <= x <= hi for (lo, hi), x in zip(box, values, strict=True)),
            "outside box",
        )
        costs.append(values[POLICIES[policy][arm]] - min(values))
    return max(costs)


def recommendations(bounds, matrix, scope):
    """Report the cautious choice, all undominated choices and any strict winner."""
    best = min(bounds[p][1] for p in scope)
    return {
        "min_upper": [p for p in scope if bounds[p][1] == best],
        "undominated": [
            p for p in scope if not any(matrix[q][p][0] < 0 for q in scope)
        ],
        "strict_winner": [
            p for p in scope if all(matrix[p][q][0] < 0 for q in scope if p != q)
        ],
    }


def choose(mid, bounds, scope):
    """Return nominal and upper-first choices under the registered tie rule."""
    return (
        min(scope, key=lambda p: (mid[p][1], p)),
        min(scope, key=lambda p: (bounds[p][1], mid[p][1], p)),
    )
