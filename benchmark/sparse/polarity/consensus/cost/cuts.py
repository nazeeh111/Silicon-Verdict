"""Attain each endpoint by integrating nested directed cuts in level space.

This program uses neither the line solver nor its affine support formula.
Each signed edge is a distinct occurrence, even if endpoints coincide.
"""

from fractions import Fraction as Q
from itertools import combinations, pairwise

from ....program import need


def gap(y, plus, minus):
    def losses(edges):
        return sum(max(0, y[a] - y[b]) for a, b in edges)

    return losses(plus) - losses(minus)


def points(rows):
    for n in range(len(rows) + 1):
        yield from combinations(rows, n)


def branch(y, chosen, minus, r):
    """Optimize a linear part minus negative hinges with one cut per level."""
    bounds = {k: (Q(v) - r, Q(v) + r) for k, v in y.items()}
    levels = sorted({t for pair in bounds.values() for t in pair})
    if not levels:
        return Q(0), {}
    selected = set(bounds)
    z = dict.fromkeys(y, levels[0])
    score = Q(0)
    for a, b in pairwise(levels):
        forced = {k for k, (lo, _) in bounds.items() if lo >= b}
        flexible = [k for k, (lo, hi) in bounds.items() if lo < b <= hi]
        best = None
        for subset in points(flexible):
            inside = forced.union(subset)
            val = sum((i in inside) - (j in inside) for i, j in chosen) - sum(
                i in inside and j not in inside for i, j in minus
            )
            if best is None or val > best:
                best = val
                largest = set(inside)
            elif val == best:
                largest.update(inside)
        need(largest <= selected, "level sets failed to nest")
        selected = largest
        for k in selected:
            z[k] += b - a
        score += best * (b - a)
    need(
        all(bounds[k][0] <= z[k] <= bounds[k][1] for k in z)
        and score == sum(z[i] - z[j] for i, j in chosen) + gap(z, [], minus),
        "incorrect primal witness",
    )
    return score, z


def solve(y, plus, minus, r):
    n = max((branch(y, s, minus, r) for s in points(plus)), key=lambda p: p[0])
    need(n[0] == gap(n[1], plus, minus), "nonattained envelope")
    return n


def parse(raw, cap):
    line = [(Q(r), Q(v)) for r, v in raw]
    need(
        line
        and line[0][0] == 0
        and line[-1][0] == cap
        and all(a < c for (a, _), (c, _) in pairwise(line)),
        "invalid curve domain",
    )
    return line


def at(line, r):
    for (a, v), (b, w) in pairwise(line):
        if a <= r <= b:
            return (v * (b - r) + w * (r - a)) / (b - a)
    raise ValueError("outside curve")


def prove(y, positive, negative, line, direction):
    """Between successive points every fixed positive branch is affine.

    Every branch must be below the target at both ends. At least one must
    meet it at both ends. Therefore the entire continuous interval is exact.
    """
    cap = line[-1][0]
    knots = {r for r, _ in line}
    for a, b in combinations(y.values(), 2):
        r = Q(abs(a - b), 2)
        if r <= cap:
            knots.add(r)
    active = None
    count = 0
    for r in sorted(knots):
        expected = direction * at(line, r)
        winners = set()
        for index, s in enumerate(points(positive)):
            score, z = branch(y, s, negative, r)
            need(score <= expected, "understated maximum")
            if score == expected:
                need(gap(z, positive, negative) == score, "missing endpoint")
                winners.add(index)
        need(winners and (active is None or active & winners), "unsupported interval")
        active = winners
        count += 1
    return count
