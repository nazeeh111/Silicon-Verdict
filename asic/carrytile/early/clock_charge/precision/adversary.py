"""Bounded-variable dual simplex with exact integer row updates.

Minimize e with t*x = |C|, -1 <= x <= 1 and |a_i*x| <= e. Keep
two nonnegative slacks per reading and one equality for the target.
Integer units apply to every reading and e. A pivot clears denominators
by a common multiple and divides the row by its content. The result
is a point and multipliers which the caller must verify independently.
"""

from fractions import Fraction as F
from math import gcd, lcm


def primitive(row):
    """Remove a common factor without changing any coefficient ratio."""
    common = gcd(*row.values())
    if common > 1:
        return {j: v // common for j, v in row.items()}
    return row


def pivot(table, base, cost, i, j):
    """Eliminate a column. Keep the basic diagonal positive."""
    if table[i][j] < 0:
        table[i] = {k: -v for k, v in table[i].items()}
    row = table[i]
    divisor = row[j]
    for r in [*table, cost]:
        if r is row or j not in r:
            continue
        common = gcd(divisor, r[j])
        left, right = divisor // common, r[j] // common
        new = {k: v * left for k, v in r.items()}
        for k, v in row.items():
            changed = new.get(k, 0) - v * right
            if changed:
                new[k] = changed
            else:
                new.pop(k, None)
        r.clear()
        r.update(primitive(new))
    base[i] = j


def boundary(center, target, rows):
    """Solve a panel with signed, possibly dependent readings."""
    n = len(target)
    if abs(center) > sum(map(abs, target)):
        raise ValueError("no point in the box reaches zero")
    if not center:
        return F(0), (F(0),) * n, (F(0),) * len(rows)
    # All rows and the target become integer multiples of 1/unit fF.
    unit = lcm(
        center.denominator,
        *(q.denominator for q in target),
        *(q.denominator for row in rows for q in row),
    )

    def integer(a):
        return a.numerator * (unit // a.denominator)

    error = n
    shadow, rhs = -2, -1
    base = [None]
    table = [{i: integer(q) for i, q in enumerate(target) if q}]
    table[0][rhs] = abs(integer(center))
    table[0][shadow] = 1
    cost = {error: -1}
    for wire in rows:
        for sign in (1, -1):
            row = {i: sign * integer(v) for i, v in enumerate(wire) if v}
            slack = n + len(base)
            row[slack], row[error] = 1, -1
            table.append(row)
            base.append(slack)
    pivot(table, base, cost, 0, max(range(n), key=lambda i: abs(target[i])))
    free = {i: 1 if v >= 0 else -1 for i, v in enumerate(target) if i != base[0]}
    free[error] = 0
    seen = set()
    ordered = False
    while True:
        state = (tuple(base), tuple(sorted(i for i, v in free.items() if v == 1)))
        if state in seen:
            if ordered:
                raise ArithmeticError("repeated ordered basis")
            ordered = True
            seen.clear()
        seen.add(state)
        values = []
        violations = []
        for i, (b, r) in enumerate(zip(base, table, strict=True)):
            numerator = r.get(rhs, 0) - sum(
                v * free[j] for j, v in r.items() if free.get(j)
            )
            divisor = r[b]
            values.append((numerator, divisor))
            low = -1 if b < n else 0
            if numerator < low * divisor:
                violations.append((b, i, -1, low))
            elif b < n and numerator > divisor:
                violations.append((b, i, 1, 1))
        if not violations:
            break

        def rank(item, ordered=ordered, values=values):
            b, i, _, bound = item
            if ordered:
                return (0, b)
            v, d = values[i]
            # Whichever unit the tableau uses, charge slacks have
            # been scaled by unit. Box coordinates are dimensionless.
            return (-F(abs(v - bound * d), d * (unit if b >= n else 1)), b)

        leaving, i, way, bound = min(violations, key=rank)
        best = None
        for j, p in table[i].items():
            if j not in free:
                continue
            direction = -1 if free[j] == 1 else 1
            if p * way * direction <= 0:
                continue
            loss = -cost.get(j, 0) * direction
            if loss < 0:
                raise ArithmeticError("invalid dual slope")
            if (
                best is None
                or loss * best[1] < best[0] * abs(p)
                or (loss * best[1] == best[0] * abs(p) and j < best[2])
            ):
                best = (loss, abs(p), j)
        if best is None:
            raise ArithmeticError("no entering variable")
        enter = best[2]
        del free[enter]
        free[leaving] = bound
        pivot(table, base, cost, i, enter)

    answer = free | {j: F(a, b) for j, (a, b) in zip(base, values, strict=True)}
    sign = -1 if center < 0 else 1
    point = tuple(F(sign * answer[i]) for i in range(n))
    radius = F(answer[error], unit)
    if radius == 0:
        return radius, point, (F(0),) * len(rows)
    scale = cost.get(shadow, 0)
    if scale <= 0:
        raise ArithmeticError("invalid multiplier scale")
    weights = tuple(
        F(cost.get(n + 2 * i + 2, 0) - cost.get(n + 2 * i + 1, 0), scale)
        for i in range(len(rows))
    )
    return radius, point, weights
