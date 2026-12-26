"""Independent upper bounds and attaining assignments for a paired loss.

Pure Python. No estimator, scorer or interval solver is imported. For one
fixed comparison for the first choice, subtract each possible comparison for
the second choice. Cancel equal error coordinates, bound each remaining term
by its absolute coefficient times the radius, then minimize these upper
bounds. The largest such bound is valid for the whole difference. We check
sharpness by evaluating both losses on one concrete perturbed table.
"""

from fractions import Fraction
from itertools import product

PARTS = {
    "free": (0, 1, 2, 3, 4, 5),
    "side": (0, 1, 0, 1, 0, 1),
    "corner": (0, 0, 1, 1, 2, 2),
    "shared": (0, 0, 0, 0, 0, 0),
}
RADII = (0, 2, 5, 10, 25, 50)


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def width(u, v, x, y):
    """L1 norm of e_u + e_v - e_x - e_y, allowing repeated indices."""
    if u == x:
        return 2 * (v != y)
    if u == y:
        return 2 * (v != x)
    return 2 if v == x or v == y else 4


def losses(timing):
    """Compute every gap directly, including the zero self-comparison."""
    return {
        j: max(
            x - y for other in timing.values() for x, y in zip(row, other, strict=True)
        )
        for j, row in timing.items()
    }


class Certificate:
    def __init__(self, timing, a, b, ids, settings):
        check(
            a in timing
            and b in timing
            and timing.keys() == ids.keys()
            and all(len(row) == len(settings) > 0 for row in timing.values())
            and all(type(t) is int for row in timing.values() for t in row),
            "incomplete integer timings",
        )
        self.timing, self.a, self.b = timing, a, b
        names = sorted(set(product(ids.values(), settings)))
        index = {k: i for i, k in enumerate(names)}
        g = {j: [index[ids[j], c] for c in settings] for j in timing}
        self.index = g
        self.size = len(names)
        self.bounds = {}
        terms = list(product(timing, range(len(settings))))
        # Aggregate coefficient over all comparisons for b. It supplies a
        # candidate vertex even when several coordinates cancel. Attainment
        # is checked separately, without assuming that vertex is sharp.
        common = [0] * self.size
        for j, d in terms:
            common[g[j][d]] += 1
            common[g[b][d]] -= 1
        for k, c in terms:
            x, y = g[a][c], g[k][c]
            direction = common.copy()
            direction[x] += len(terms)
            direction[y] -= len(terms)
            constants = {}
            for j, d in terms:
                slope = width(x, g[j][d], y, g[b][d])
                gap = (timing[a][c] - timing[k][c]) - (timing[b][d] - timing[j][d])
                if slope not in constants or 4 * gap < constants[slope]:
                    constants[slope] = 4 * gap
            self.bounds[k, c] = constants, [1 if u >= 0 else -1 for u in direction]

    def realize(self, signs, p, q, term):
        check(
            len(signs) == self.size
            and all(type(s) is int and abs(s) == 1 for s in signs)
            and term in self.bounds,
            "unknown vertex or active comparison",
        )
        adjusted = {
            j: [
                4 * q * t + p * signs[u]
                for t, u in zip(row, self.index[j], strict=True)
            ]
            for j, row in self.timing.items()
        }
        k, c = term
        first = adjusted[self.a][c] - adjusted[k][c]
        for x in adjusted.values():
            check(
                all(a - y <= first for a, y in zip(adjusted[self.a], x, strict=True)),
                "first comparison not active",
            )
        second = max(
            b - y
            for x in adjusted.values()
            for b, y in zip(adjusted[self.b], x, strict=True)
        )
        return first - second

    def upper(self, r, saved=None, orientation=1):
        check(isinstance(r, (int, Fraction)) and r >= 0, "invalid error radius")
        p, q = r.numerator, r.denominator
        # Work in integer units even when evaluating a nonintegral root.
        val, term = max(
            (min(q * b + p * m for m, b in lines.items()), term)
            for term, (lines, _) in self.bounds.items()
        )
        check(
            self.realize(self.bounds[term][1], p, q, term) == val, "upper bound loose"
        )
        if saved is not None:
            named = saved["competitor"], saved["setting"]
            check(
                orientation in (-1, 1)
                and self.realize(saved["signs"], p, q, named) == val
                and saved["value_quarter_fs"] * q == orientation * val,
                "saved assignment fails",
            )
        return Fraction(val, q)


def confirm_pair(timing, a, b, ids, part, stored):
    lo = Certificate(timing, b, a, ids, part)
    hi = Certificate(timing, a, b, ids, part)
    check(set(stored["radii"]) == set(map(str, RADII)), "missing error budget")
    intervals = {}
    for ps in RADII:
        pair = stored["radii"][str(ps)]
        r = ps * 4000
        intervals[ps] = -lo.upper(r, pair["low"], -1), hi.upper(r, pair["high"])
    value = intervals[0][0]
    root = stored["erase_quarter_fs"]
    check(type(root) is int and root >= 0, "invalid first individual tie")
    toward = lo if value > 0 else hi
    check(
        toward.upper(root) >= 0 and (not root or toward.upper(root - 1) < 0),
        "incorrect individual tie",
    )
    return intervals, lo, hi


def confirm_root(certificates, initial_fs, answer):
    """Check the exact rational root and its least integer bracket.

    Every intercept is a multiple of four and width() returns 0, 2 or 4.
    Any two nonparallel lines therefore cross at an integer in quarter-fs
    units. A strictly negative left endpoint and an exact root in the next
    unit interval establish minimality by monotonicity and linearity.
    """
    check(answer["sum_fs"] == initial_fs, "wrong orientation")
    toward = [lo if initial_fs > 0 else hi for lo, hi in certificates]
    tie = answer["tie"]
    check(tie is not None, "the archived study must have a finite tie")
    r = Fraction(tie["quarter_fs"])
    x, y = tie["bracket"]
    check(
        4000 * Fraction(tie["radius_ps"]) == r
        and type(x) is type(y) is int
        and ((x == y == r == 0 and not initial_fs) or (0 <= x < r <= y == x + 1)),
        "bad zero bracket",
    )

    def total(k):
        return sum(c.upper(k) for c in toward)

    left, right = total(x), total(y)
    check(
        [left, right] == tie["values"]
        and (left < 0 or not r)
        and total(r) == 0
        and right >= 0,
        "aggregate root disagrees",
    )
    return r / 4000
