"""Candidate generation only. The proof checker has no simplex dependency."""

from collections import Counter
from fractions import Fraction as F
from math import fsum

from .proof import threshold


def eliminate(row, factor, pivot):
    if not factor:
        return
    for j, v in pivot.items():
        w = row.get(j, 0) - factor * v
        if w:
            row[j] = w
        else:
            row.pop(j, None)


def candidate(center, unit, rows, target, exact=False):
    """Try an active set after orienting the private pivots.

    With A x = e 1 and t x = |C|, eliminate one private column per
    row. The remaining equations express the basic variables and -e
    as affine functions of box variables. Starting at the dual optimum
    for the current basis, exchange a violating variable for the one
    giving the smallest loss per unit of movement. A failure to converge
    or to obtain a certificate says nothing about the desired limit.
    """

    def ratio(n, d):
        return F(n, d) if exact else n / d

    rows = dict(rows)
    keys = sorted(rows)
    freq = Counter(j for r in rows.values() for j in r)
    basis = []
    for key in keys:
        row = rows[key]
        eligible = [j for j in row if freq[j] == 1 and target[j] * row[j] > 0]
        if not eligible:
            # The box uses absolute deviations. Reversing the sign of
            # one entire row leaves its feasible set unchanged.
            rows[key] = row = {j: -v for j, v in row.items()}
            eligible = [j for j in row if freq[j] == 1 and target[j] * row[j] > 0]
            if not eligible:
                raise ValueError(
                    "no compatible private pivot, use the general panel solver"
                )
        basis.append(max(eligible, key=lambda j: (abs(row[j]), -j)))

    scale = [ratio(target[j], rows[key][j]) for j, key in zip(basis, keys, strict=True)]
    norm = sum(scale)
    free = sorted(set(freq) - set(basis))
    objective = {j: ratio(target[j], unit) for j in free}
    # -1 represents the constant term. Untouched coordinates can
    # maximize their contribution without affecting the selected rows.
    objective[-1] = ratio(
        sum(abs(v) for j, v in target.items() if j not in freq) - abs(center), unit
    )
    table = []
    for i, key in enumerate(keys):
        row = {j: ratio(v, unit) for j, v in rows[key].items() if j != basis[i]}
        eliminate(objective, scale[i], row)
        table.append(row)
    objective = {j: v / norm for j, v in objective.items() if v}
    for i, key in enumerate(keys):
        eliminate(table[i], -1, objective)
        factor = ratio(unit, rows[key][basis[i]])
        table[i] = {j: factor * v for j, v in table[i].items()}

    x = {j: 1 if objective.get(j, 0) >= 0 else -1 for j in free}
    x[-1] = 1
    total = sum if exact else fsum
    for _ in range(500):
        values = [-total(v * x[j] for j, v in row.items()) for row in table]
        i = max(range(len(basis)), key=lambda m: (abs(values[m]), -m))
        if abs(values[i]) <= (1 if exact else 1 + 1e-12):
            break
        bound = 1 if values[i] > 0 else -1
        candidates = [
            (abs(objective.get(j, 0) / v), -abs(v), j)
            for j, v in table[i].items()
            if j >= 0 and bound * x[j] * v < 0
        ]
        if not candidates:
            raise ValueError("no entering column")
        _, _, j = min(candidates)
        divisor = table[i].pop(j)
        table[i][basis[i]] = ratio(1, 1)
        pivot = {index: v / divisor for index, v in table[i].items()}
        for row in [objective, *table]:
            if row is not table[i]:
                eliminate(row, row.pop(j, 0), pivot)
        table[i] = pivot
        x[basis[i]] = bound
        basis[i] = j
        del x[j]
    else:
        raise ValueError("pivot limit")
    negative = sum(
        1 << j for j, v in target.items() if j not in basis and x.get(j, v) < 0
    )
    return [basis, format(negative, "x")]


def solve(center, unit, rows, target):
    # Try a fast proposal. Numerical degeneracy falls back to exact
    # pivots. In both cases each returned proof must close exactly.
    args = (center, unit, rows, target)
    try:
        cert = candidate(*args)
        return threshold(*args, cert), cert
    except (ArithmeticError, ValueError):
        cert = candidate(*args, exact=True)
        return threshold(*args, cert), cert
