"""Learn one low-dimensional timing correction per library on known pilot queries."""

from fractions import Fraction as F

from manufacturing.comparison import CORNERS, fs
from manufacturing.records import require

POLICIES = ("interval", "midpoint", "low", "high", "corrected")
WIDTH = 7


def bounds(row):
    left, right = map(fs, row["period_ps"])
    require(0 < left <= right, "SDF period")
    return left, right


def features(row):
    """Rational features. Delays arrive in ps. Use fs internally."""
    a, b = bounds(row)

    def center(key, scale):
        return F(sum(map(fs, row[key])), 2 * scale * 1000)

    return (
        F(1),
        F(a + b, 2_000_000),
        F(b - a, 100_000),
        F(row["logic_stages"], 10),
        center("wire_ps", 10),
        center("setup_ps", 100),
        center("capture_minus_launch_ps", 10),
    )


def solve(matrix):
    """Solve a symmetric positive definite system. Preserve exact coefficients."""
    n = len(matrix)
    require(n > 0 and all(len(row) == n + 1 for row in matrix), "matrix")
    a = [[F(x) for x in line] for line in matrix]
    for j in range(n):
        require(a[j][j] > 0, "nonpositive pivot")
        a[j] = [q / a[j][j] for q in a[j]]
        for k in range(n):
            if k != j:
                a[k] = [a[k][i] - a[k][j] * a[j][i] for i in range(n + 1)]
    return [r[-1] for r in a]


def learn(samples):
    """Inputs are unique timing scripts checked against the original replies."""
    model = {}
    for c in CORNERS:
        normal = [
            [F(int(i == j and i > 0)) for j in range(WIDTH + 1)] for i in range(WIDTH)
        ]
        count = 0
        for corner, path, y, _ in samples.values():
            if corner != c:
                continue
            r = path["timing"][corner]
            x = features(r)
            target = F(2 * y - sum(bounds(r)), 2000)
            for i, val in enumerate(x):
                for j, w in enumerate((*x, target)):
                    normal[i][j] += val * w
            count += 1
        require(count == 200, "wrong pilot count")
        beta = solve(normal)
        require(
            all(
                sum(a * b for a, b in zip(r[:-1], beta, strict=True)) == r[-1]
                for r in normal
            ),
            "fit mismatch",
        )
        model[c] = beta
    return model


def estimates(row, beta):
    a, b = bounds(row)
    effect = sum(x * w for x, w in zip(features(row), beta, strict=True))
    middle = F(a + b, 2)
    center = round(middle + 1000 * effect)
    require(center > 0, "predicted nonpositive period")
    pts = {
        "midpoint": round(middle),
        "low": round(F(7 * a + b, 8)),
        "high": round(F(a + 7 * b, 8)),
        "corrected": center,
    }
    return {"interval": (a, b), **{k: (v, v) for k, v in pts.items()}}


def margins(periods, limits):
    """Evaluate both candidate winners in fs. Lower endpoint bounds headroom."""
    require(len(periods) == len(limits) == 6, "conditions")
    gaps = [[], []]
    ctrl = []
    for row, limit in zip(periods, limits, strict=True):
        require(len(row) == 4 and all(0 < a <= b for a, b in row), "lane shape")
        ctrl.append(min(a for a, _ in row) - limit)
        for (a, b), (c, d) in zip(row[:2], row[2:], strict=True):
            gaps[0].append(c - b)
            gaps[1].append(a - d)
    headroom = min(ctrl)
    leads = [min(q) for q in gaps]
    scores = [min(d, headroom) for d in leads]
    return {
        "winner": int(scores[1] > scores[0]),
        "score": max(scores),
        "headroom": headroom,
        "leads": leads,
    }
