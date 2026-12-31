"""Verify an exact error limit using two small linear systems.

The search code is deliberately absent from this module. One multiplier
vector protects every point below the limit. One box point realizes zero
at that limit. Neither witness by itself proves optimality.
"""

from fractions import Fraction as F
from math import lcm

from ..audit import must


def linear(matrix, vector):
    """Solve a nonsingular square system by exact row reduction."""
    a = [[F(x) for x in r] + [F(v)] for r, v in zip(matrix, vector, strict=True)]
    must(all(len(r) == len(a) + 1 for r in a), "not square")
    for i in range(len(a)):
        p = next((k for k in range(i, len(a)) if a[k][i]), None)
        must(p is not None, "singular basis")
        a[i], a[p] = a[p], a[i]
        a[i] = [v / a[i][i] for v in a[i]]
        for k in range(len(a)):
            if k != i and a[k][i]:
                a[k] = [u - v * a[k][i] for u, v in zip(a[k], a[i], strict=True)]
    return [r[-1] for r in a]


def recover(center, rows, target, proof):
    """Return the threshold, multipliers and zero-score point in integer model units.

    The target indices refer to compressed terminal coordinates. A certificate
    specifies the free coordinates and one bit per saturated coordinate.
    It need not store rounded multipliers, readings or a floating-point optimum.
    """
    must(
        center and rows and target and type(proof) is list and len(proof) == 2, "proof"
    )
    pivots, word = proof
    n = len(rows)
    must(
        type(pivots) is list
        and len(pivots) == n
        and all(type(j) is int and j in target and j >= 0 for j in pivots)
        and len(set(pivots)) == n,
        "basis indices",
    )
    must(type(word) is str and 1 <= len(word) <= max(target) // 4 + 1, "sign length")
    bits = int(word, 16)
    must(bits >= 0 and word == format(bits, "x"), "sign encoding")
    fixed = {j: (-1 if bits >> j & 1 else 1) for j in target if j not in pivots}
    must(sum(1 << j for j, s in fixed.items() if s < 0) == bits, "stray sign bit")
    names = sorted(rows)
    group = [rows[k] for k in names]
    matrix = [[r.get(j, 0) for j in pivots] for r in group]

    # Tight dual residuals determine the multipliers. Use a common
    # denominator so the large sparse product uses integers only.
    lam = linear(zip(*matrix, strict=True), [target[j] for j in pivots])
    denominator = lcm(*(q.denominator for q in lam))
    numerators = [int(q * denominator) for q in lam]
    residual = {j: v * denominator for j, v in target.items()}
    for num, row in zip(numerators, group, strict=True):
        for j, a in row.items():
            residual[j] -= num * a
    norm = sum(map(abs, numerators))
    margin = abs(center) * denominator - sum(map(abs, residual.values()))
    must(norm > 0 and margin > 0, "no strict sign at reference")
    radius = F(margin, norm)

    # The stored point is a candidate for t*x = |C|. If C is negative
    # its reflection will make C - t*x zero. Check the original equations.
    must(all(residual[j] * s >= 0 for j, s in fixed.items()), "nonoptimal signs")
    rhs = [
        ((q > 0) - (q < 0)) * radius - sum(a * fixed.get(j, 0) for j, a in row.items())
        for q, row in zip(lam, group, strict=True)
    ]
    point = fixed | dict(zip(pivots, linear(matrix, rhs), strict=True))
    must(all(abs(v) <= 1 for v in point.values()), "outside terminal box")
    if center < 0:
        point = {j: -x for j, x in point.items()}
    must(sum(t * point[j] for j, t in target.items()) == center, "tree is not zero")
    deviation = max(abs(sum(a * point[j] for j, a in r.items())) for r in group)
    must(deviation == radius, "reading mismatches")
    return radius, dict(zip(names, lam, strict=True)), point


def threshold(center, unit, rows, target, proof):
    """In the tables 10**9 model units equal one fF, before integer scaling."""
    must(type(unit) is int and unit > 0, "scale")
    return recover(center, rows, target, proof)[0] / (unit * 10**9)
