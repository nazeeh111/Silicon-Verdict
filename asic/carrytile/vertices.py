"""Check the lane-offset bound from the twelve observations by vertex enumeration.

Only Python's standard library is needed. Read original scores in address order.
The unknowns are Direct minus Skip, Neural minus Skip, first-slot cost and the
largest per-period error. Within each layout, subtracting periods removes its
free intercept. The best intercept bisects those two residuals.
"""

from fractions import Fraction as F
from functools import lru_cache
from itertools import combinations, permutations

NAMES = ("default", "neural", "skip8")
PAIRS = tuple(permutations(NAMES, 2))


def determinant(rows):
    n = len(rows)
    if n == 1:
        return rows[0][0]
    return sum(
        (-1 if j % 2 else 1) * n0 * determinant([x[:j] + x[j + 1 :] for x in rows[1:]])
        for j, n0 in enumerate(rows[0])
        if n0
    )


@lru_cache(maxsize=2)
def vertices(slot):
    # Each inequality is a row a with a.x <= b in actual lane order.
    rows = []
    for i, j in PAIRS:
        direction = tuple(int(i == k) - int(j == k) for k in NAMES[:2])
        for sign in (1, -1):
            rows.append(
                tuple(sign * x for x in direction) + ((sign,) if slot else ()) + (-2,)
            )
    n = len(rows[0])
    bases = []
    for support in combinations(range(len(rows)), n):
        mat = [rows[i] for i in support]
        det = determinant(mat)
        if not det:
            continue
        adj = []
        for col in range(n):
            cofactors = []
            for ix in range(n):
                minor = [row[:col] + row[col + 1 :] for row in mat[:ix] + mat[ix + 1 :]]
                cofactors.append(
                    (-1 if (ix + col) % 2 else 1)
                    * determinant(minor)
                    * (1 if det > 0 else -1)
                )
            adj.append(tuple(cofactors))
        bases.append((support, adj, abs(det)))
    return rows, bases


def optimum(table, slot=True):
    if set(table) != set(PAIRS) or any(set(table[p]) != set(p) for p in PAIRS):
        raise ValueError("incomplete comparison")
    rhs = []
    for pair in PAIRS:
        y = table[pair]
        rhs.extend((y[pair[0]] - y[pair[1]], y[pair[1]] - y[pair[0]]))
    rows, bases = vertices(slot)
    best = None
    for support, adj, den in bases:
        b = [rhs[i] for i in support]
        values = [sum(x * y for x, y in zip(a, b, strict=True)) for a in adj]
        if values[-1] < 0:
            continue
        if best is not None and values[-1] * best.denominator >= den * best.numerator:
            continue
        if all(
            sum(x * y for x, y in zip(row, values, strict=True)) <= den * val
            for row, val in zip(rows, rhs, strict=True)
        ):
            best = F(values[-1], den)
    if best is None:
        raise ValueError("missing vertex")
    return best


def verify(table, fit):
    z = optimum(table)
    if z != F(fit["minimum_fs"]) or optimum(table, False) != F(fit["without_slot_fs"]):
        raise ValueError("wrong minimax bound")
    scores = {k: F(v) for k, v in fit["theta_fs"].items()}
    slot = F(fit["slot_cost_fs"])
    residual = []
    if set(fit["witness_fs"]) != {i + "/" + j for i, j in PAIRS}:
        raise ValueError("wrong layout set")
    for i, j in PAIRS:
        item = fit["witness_fs"][i + "/" + j]
        base = F(item["offset"])
        delta = [
            table[i, j][i] - scores[i] - base - slot,
            table[i, j][j] - scores[j] - base,
        ]
        if delta != list(map(F, item["residuals"])):
            raise ValueError("different fitted periods")
        residual.extend(map(abs, delta))
    if max(residual) != z:
        raise ValueError("wrong witness")
    return z
