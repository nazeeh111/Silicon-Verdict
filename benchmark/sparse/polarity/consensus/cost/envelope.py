"""Exact signed differences of positive pair gaps over common error boxes."""

import argparse
from fractions import Fraction as Q
from itertools import combinations, pairwise

from ....program import canonical, need
from . import ledger


def vectors(names, edges):
    current = {(0,) * len(names)}
    for u, v in edges:
        current = current.union(
            tuple(d + (a == u) - (a == v) for a, d in zip(names, row, strict=True))
            for row in current
        )
    return current


def support(plus, minus, y):
    """One lower envelope per positive branch, using integral arc flows."""
    names = sorted({i for edge in plus + minus for i in edge})
    a, b = vectors(names, plus), vectors(names, minus)
    result = []
    for u in sorted(a):
        lines = set()
        for v in b:
            diff = [x - t for x, t in zip(u, v, strict=True)]
            lines.add(
                (
                    sum(y[i] * z for i, z in zip(names, diff, strict=True)),
                    sum(map(abs, diff)),
                )
            )
        result.append(sorted(lines))
    return result


def simplify(points):
    line = []
    for r, v in points:
        while len(line) >= 2:
            (a, b), (x, y) = line[-2:]
            if (y - b) * (r - x) != (v - y) * (x - a):
                break
            line.pop()
        line.append((Q(r), Q(v)))
    return line


def curve(plus, minus, y, cap=ledger.CAP):
    """All pairwise intersections suffice for every maximum or minimum."""
    family = support(plus, minus, y)
    grid = {Q(0), Q(cap)}
    for (a, b), (c, d) in combinations(
        sorted({item for lines in family for item in lines}), 2
    ):
        if b != d:
            x = Q(c - a, b - d)
            if 0 < x < cap:
                grid.add(x)
    return simplify(
        (r, max(min(a + b * r for a, b in lines) for lines in family))
        for r in sorted(grid)
    )


def value(line, r):
    for (x, y), (u, v) in pairwise(line):
        if x <= r <= u:
            return y + (r - x) * (v - y) / (u - x)
    raise ValueError("radius outside certificate")


def combine(curves):
    radii = sorted({r for line in curves for r, _ in line})
    return simplify((r, sum(value(line, r) for line in curves)) for r in radii)


def tie(upper):
    """First r for which a nondecreasing upper curve reaches zero."""
    if upper[0][1] >= 0:
        return Q(0)
    for (x, y), (u, v) in pairwise(upper):
        if v >= 0:
            return x - (u - x) * y / (v - y)
    return None


def encode(line):
    return [[str(x), str(y)] for x, y in line]


def analyze():
    periods, ranked = ledger.read()
    report = ledger.metrics(periods, ranked)
    local = {}
    relaxed = {r: [0, 0] for r in ledger.SETTINGS}
    for task, y in sorted(periods.items()):
        p, n = ledger.exclusive(ranked[task])
        local[task] = [curve(n, p, y), curve(p, n, y)]
        for r, bounds in relaxed.items():
            bounds[0] -= ledger.limits(n, p, y, r)
            bounds[1] += ledger.limits(p, n, y, r)
    lower_neg, upper = (combine([v[i] for v in local.values()]) for i in range(2))
    lower = [(x, -y) for x, y in lower_neg]
    need(
        lower[0][1] == upper[0][1] == sum(report["by_task"].values()),
        "nominal contrast",
    )
    root = tie(lower_neg if upper[0][1] > 0 else upper)
    return {
        **ledger.metadata(),
        **report,
        "curves": {
            task: {
                "lower": encode([(x, -y) for x, y in pair[0]]),
                "upper": encode(pair[1]),
            }
            for task, pair in local.items()
        },
        "lower": encode(lower),
        "upper": encode(upper),
        "tie": None if root is None else str(root),
        "sample": {
            str(r): {
                "shared": [str(value(f, r)) for f in (lower, upper)],
                "independent": relaxed[r],
            }
            for r in ledger.SETTINGS
        },
    }


def run(record=False):
    result = analyze()
    raw = canonical(result)
    if record:
        with ledger.OUT.open("xb") as f:
            f.write(raw)
    need(raw == ledger.OUT.read_bytes(), "changed loss comparison")
    print(
        "Retrospective", result["budget"]["6"], result["sample"], result["tie"], "HOLD"
    )


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--record", action="store_true")
    run(**vars(arg.parse_args()))
