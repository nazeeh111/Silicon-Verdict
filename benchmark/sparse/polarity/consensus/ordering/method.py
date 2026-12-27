"""Exact sensitivity of a contrast of strict reversal counts.

Input periods are integer fs. A threshold code 2*d means r>=d/2 fs.
Code 2*d+1 means r>d/2 fs. The first quarter-fs probe in either set is
code/4 fs. No discretization of the continuous perturbation box is needed.
"""

from itertools import product

from ....program import need

MODELS = ("routed", "separate", "persistent")
CAP = 25000


def sign(x):
    return int(x > 0) - int(x < 0)


def feasible(size, arcs):
    """Difference constraints z_j >= z_i + weight, possibly strict.

    For exact comparison replace the infinitesimal by one integer unit
    after scaling by 4*(n+1). Empty paths supply zero at each vertex.
    """
    need(size > 0, "empty variable set")
    scale = 4 * (size + 1)
    edges = [(a, b, x * scale + int(strict)) for a, b, x, strict in arcs]
    values = [0] * size
    for _ in range(size):
        changed = False
        for a, b, w in edges:
            if values[b] < values[a] + w:
                values[b] = values[a] + w
                changed = True
        if not changed:
            break
    else:
        return None
    peak = max(values)
    whole, strict = divmod(peak, scale)
    need(strict < size, "unexpected walk length")
    code = 2 * whole + int(strict > 0)
    # Probe a closed endpoint exactly. Use the first quarter-fs inside
    # an open interval. Store offsets in 1/scale fs ticks.
    centered = [v - code * (scale // 4) for v in values]
    need(all(4 * abs(v) <= code * scale for v in centered), "unattained order")
    return code, centered


def relations(i, j, delta, order):
    if order <= 0:
        yield i, j, delta, order < 0
    if order >= 0:
        yield j, i, -delta, order > 0


def patterns(margins, indices, radius):
    options = [(sign(d),) if abs(d) > 2 * radius else (-1, 0, 1) for d in margins]
    for order in product(*options):
        yield (
            order,
            [
                edge
                for (i, j), x, s in zip(indices, margins, order, strict=True)
                for edge in relations(i, j, x, s)
            ],
        )


def table(points, weights, model, radius=CAP):
    """One complete table of least thresholds, by attainable local score.

    A point has (mapped period, maximum of the two routed typical periods).
    Each map digest is represented by one canonical identifier. The weight
    of an unordered pair is the difference of its query multiplicities.
    """
    need(model in MODELS and type(radius) is int and radius >= 0, "unknown error model")
    need(
        all(len(v) == 2 and all(type(x) is int for x in v) for v in points.values()),
        "periods in fs",
    )
    need(
        all(
            a < b and a in points and b in points and type(w) is int
            for (a, b), w in weights.items()
        ),
        "invalid pair",
    )
    pairs = [k for k in sorted(weights) if weights[k]]
    nodes = sorted({j for k in pairs for j in k})
    k = len(nodes)
    if not k:
        return {
            "nodes": [],
            "scale": 4,
            "scores": {"0": {"threshold": 0, "offsets": []}},
        }
    index = {v: i for i, v in enumerate(nodes)}
    ends = [(index[a], index[b]) for a, b in pairs]
    x, y = zip(
        *[(points[i][0] - points[j][0], points[i][1] - points[j][1]) for i, j in pairs],
        strict=True,
    )
    pre = (
        [(tuple(map(sign, x)), [])] if model == "routed" else patterns(x, ends, radius)
    )
    copies = k if model == "separate" else 0
    post = list(patterns(y, [(i + copies, j + copies) for i, j in ends], radius))
    n = k + copies
    answers = {}
    for (p, first), (q, second) in product(pre, post):
        gain = sum(
            weights[pair] for pair, l, r in zip(pairs, p, q, strict=True) if l * r == -1
        )
        previous = answers.get(str(gain))
        if previous and previous["threshold"] == 0:
            continue
        result = feasible(n, first + second)
        if result is None:
            continue
        code, z = result
        if code <= 4 * radius and (not previous or previous["threshold"] > code):
            answers[str(gain)] = {"threshold": code, "offsets": z}
    need(
        answers and min(r["threshold"] for r in answers.values()) == 0,
        "nominal missing",
    )
    return {"nodes": nodes, "scale": 4 * (n + 1), "scores": answers}


def fold(tasks):
    """Use max to require all tasks, min over realizations of the same sum."""
    cumulative = {0: 0}
    for row in tasks:
        next_scores = {}
        for a, t in cumulative.items():
            for b, record in row["scores"].items():
                total = a + int(b)
                level = max(t, record["threshold"])
                if total not in next_scores or next_scores[total] > level:
                    next_scores[total] = level
        cumulative = next_scores
    return dict(sorted(cumulative.items()))


def report(tasks):
    totals = fold(tasks)
    radii = (0, 1, 2, 5, 10, 25)
    span = {}
    for ps in radii:
        possible = [v for v, threshold in totals.items() if threshold <= 4000 * ps]
        span[str(ps)] = [min(possible), max(possible)]
    return {
        "scores": {str(v): code for v, code in totals.items()},
        "first_tie": totals.get(0),
        "first_negative": min((t for v, t in totals.items() if v < 0), default=None),
        "first_nonpositive": min(
            (t for v, t in totals.items() if v <= 0), default=None
        ),
        "range_at_ps": span,
    }
