"""Exact oracle for arbitrary signed rows, including dependent or unused ones.

Minimize e with t*x=|C|, -1<=x<=1, and each selected |a_i*x|<=e.
A bounded-variable dual simplex keeps two slack rows per chosen wire and
one target equality. Recheck both witnesses outside this search.
"""

from fractions import Fraction as F


def pivot(table, basis, cost, index, entering):
    divisor = table[index][entering]
    row = {j: v / divisor for j, v in table[index].items()}
    for other in [*table, cost]:
        if other is table[index] or entering not in other:
            continue
        factor = other[entering]
        for j, x in row.items():
            value = other.get(j, 0) - factor * x
            if value:
                other[j] = value
            else:
                other.pop(j, None)
    basis[index] = entering
    table[index] = row


def boundary(center, target, rows):
    """Return a radius, a box point reaching zero and signed multipliers.

    All input rows have already been divided by their positive allowances.
    The caller handles a target that cannot cross zero even with no wires.
    """
    n = len(target)
    if abs(center) > sum(map(abs, target)):
        raise ValueError("no point in the box reaches zero")
    if center == 0:
        return F(0), (F(0),) * n, (F(0),) * len(rows)
    error = n
    # Columns -2 and -1 are fixed. One tracks the equality's dual
    # multiplier and one holds the right hand side.
    shadow, rhs = -2, -1
    basis = [None]
    table = [{i: F(v) for i, v in enumerate(target) if v}]
    table[0][shadow] = F(1)
    table[0][rhs] = abs(F(center))
    cost = {error: F(-1)}
    for wire in rows:
        for sign in (1, -1):
            row = {i: F(sign * a) for i, a in enumerate(wire) if a}
            slack = n + len(basis)
            row[slack], row[error] = F(1), F(-1)
            table.append(row)
            basis.append(slack)
    pivot(table, basis, cost, 0, max(range(n), key=lambda i: abs(target[i])))
    free = {i: 1 if v >= 0 else -1 for i, v in enumerate(target) if i != basis[0]}
    free[error] = 0

    # Bland ordering on leaving and tied entering indices. Test the
    # inferred point and bound after the last pivot, never a tolerance.
    seen = set()
    while True:
        state = (tuple(basis), tuple(sorted(j for j, v in free.items() if v == 1)))
        if state in seen:
            raise ArithmeticError("repeated dual basis")
        seen.add(state)
        solution = []
        violations = []
        for i, (b, r) in enumerate(zip(basis, table, strict=True)):
            x = r.get(rhs, F(0)) - sum(v * free[j] for j, v in r.items() if free.get(j))
            solution.append(x)
            low = -1 if b < n else 0
            if x < low:
                violations.append((b, i, -1, low))
            elif b < n and x > 1:
                violations.append((b, i, 1, 1))
        if not violations:
            break
        leaving, i, way, bound = min(violations)
        candidates = []
        for j, p in table[i].items():
            if j not in free:
                continue
            direction = -1 if free[j] == 1 else 1
            if p * way * direction > 0:
                loss = -cost.get(j, F(0)) * direction
                if loss < 0:
                    raise ArithmeticError("invalid dual slope")
                candidates.append((loss / abs(p), j))
        if not candidates:
            raise ArithmeticError("no feasible entering variable")
        _, enter = min(candidates)
        del free[enter]
        free[leaving] = bound
        pivot(table, basis, cost, i, enter)
    values = free | dict(zip(basis, solution, strict=True))
    sign = -1 if center < 0 else 1
    point = tuple(F(sign * values[i]) for i in range(n))
    radius = F(values[error])
    if not radius:
        return radius, point, (F(0),) * len(rows)
    scale = cost.get(shadow, F(0))
    if scale <= 0:
        raise ArithmeticError("invalid multiplier scale")
    lam = tuple(
        (cost.get(n + 2 * i + 2, 0) - cost.get(n + 2 * i + 1, 0)) / scale
        for i in range(len(rows))
    )
    return radius, point, lam
