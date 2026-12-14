"""Exact error thresholds for the difference of two fixed choices' regret."""

from collections import namedtuple
from fractions import Fraction

PPM = 1_000_000
GRID = (0, 1000, 5000, 10000, 20000, 50000, 100000)
Trial = namedtuple("Trial", ("cost", "x", "y"))
Vertex = namedtuple("Vertex", ("delta", "high"))


def require(condition, cause):
    if not condition:
        raise ValueError(cause)


def upper(trial, radius):
    """Attain the maximum. A bit set in high raises both orientations."""
    costs, i, j = trial
    require(type(radius) is int and 0 <= radius < PPM, "relative error")
    require(
        all(type(c) is int and c > 0 for c in costs)
        and all(type(k) is int and 0 <= k < len(costs) for k in (i, j)),
        "bad cost or selection",
    )
    if i == j:
        return Vertex(Fraction(), 0)
    diff = costs[i] * (PPM + radius) - costs[j] * (PPM - radius)
    mask = 1 << i if diff >= 0 else ((1 << len(costs)) - 1) ^ (1 << j)
    oracle = min(
        c * (PPM + radius if mask >> k & 1 else PPM - radius)
        for k, c in enumerate(costs)
    )
    return Vertex(Fraction(100 * diff, oracle), mask)


def endpoints(t, radius):
    worst = upper(t, radius)
    reverse = upper(Trial(t.cost, t.y, t.x), radius)
    return Vertex(-reverse.delta, reverse.high), worst


def movement(base, possible):
    """Minimum set of tasks at their adverse vertices that removes strict sign."""
    require(base.keys() == possible.keys() and base, "population")
    start = sum(base.values())
    if start == 0:
        return []
    sign = 1 if start > 0 else -1
    moves = {key: sign * (base[key] - possible[key]) for key in base}
    require(min(moves.values()) >= 0, "invalid adverse bound")
    remaining = abs(start)
    subset = []
    for key in sorted(base, key=lambda k: (-moves[k], k)):
        subset.append(key)
        remaining -= moves[key]
        if remaining <= 0:
            return subset
    return None


def rational(x):
    return [x.numerator, x.denominator]


def contrast(tasks):
    """All arithmetic to the decision is exact. Rounded numbers are display only."""
    require(len(tasks) > 0, "no eligible tasks")
    keys = sorted(tasks)
    n = len(keys)
    base = {k: upper(tasks[k], 0).delta for k in keys}
    net = sum(base.values())
    reverse = net > 0

    def ambiguous(e):
        total = sum(
            upper(Trial(t.cost, t.y, t.x) if reverse else t, e).delta
            for t in tasks.values()
        )
        return total >= 0

    left, right = -1, PPM
    while right - left > 1:
        m = (left + right) // 2
        if ambiguous(m):
            right = m
        else:
            left = m
    radius = right if right < PPM else None
    probes = sorted(set(GRID) | ({left, right} - {-1, PPM}))
    series = []
    for e in probes:
        vertices = {key: endpoints(tasks[key], e) for key in keys}
        lower, higher = [sum(w[j].delta for w in vertices.values()) / n for j in (0, 1)]
        changes = movement(
            base, {k: w[0 if reverse else 1].delta for k, w in vertices.items()}
        )
        require(
            (lower <= 0 <= higher) == (changes is not None) == (e >= right),
            "inconsistent sign",
        )
        series.append(
            {
                "ppm": e,
                "mean_pp": [float(lower), float(higher)],
                "exact_pp": [rational(lower), rational(higher)],
                "high_masks": [[v.high for v in vertices[k]] for k in keys],
                "fewest_tasks": len(changes) if changes is not None else None,
                "tasks": changes,
            }
        )
    return {
        "tasks": keys,
        "filtered_graph_choices": [[tasks[k].x, tasks[k].y] for k in keys],
        "distinct_decisions": sum(t.x != t.y for t in tasks.values()),
        "original_mean_pp": float(net / n),
        "first_ambiguous_ppm": radius,
        "probes": series,
    }
