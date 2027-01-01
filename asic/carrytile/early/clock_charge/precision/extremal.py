"""Generate exact stress panels for the one-unavailable-wire access bound."""

import argparse
import json
from fractions import Fraction as F


def access_cap(k):
    if type(k) is not int or k < 1:
        raise ValueError("positive reading count required")
    return (k + 2) ** 2 // 4


def shape(k):
    n = access_cap(k)
    if k == 1:
        return n, 2, 0
    r = (k + 2) // 2
    return n, r, k + 1 - r


def marker(i):
    return f"m{i + 1}"


def block(i, p):
    return [f"b{i + 1}.{h + 1}" for h in range(p)]


def winners(k):
    _, r, p = shape(k)
    return [
        tuple(sorted([marker(j) for j in range(r) if j != i] + block(i, p)))
        for i in range(r)
    ]


def raw(k):
    """The rows act on x_1,...,x_r, the shared coordinate, then r private blocks."""
    _, r, p = shape(k)
    if k == 1:
        return {"m1": [1], "m2": [1]}, [1]
    dim = r * p + 1

    def axis(i):
        return [int(j == i) for j in range(dim)]

    rows = {}
    for i in range(r):
        rows[marker(i)] = [(r - 1) * v for v in axis(i)]
        last = axis(i)
        last[r] = 1
        names = block(i, p)
        for j, name in enumerate(names[:-1], r + 1 + i * (p - 1)):
            rows[name] = axis(j)
            last[j] = -1
        rows[names[-1]] = last
    direction = [1] * dim
    direction[r] = p
    return rows, direction


def example(k, dense=True):
    """Return a public panel JSON document. Target equals the sum of all rows."""
    _, _, p = shape(k)
    rows, direction = raw(k)
    if dense and k > 1:
        for key, v in rows.items():
            shift = sum(a * w for a, w in zip(v, direction, strict=True))
            rows[key] = [(p + 1) * (a + shift) for a in v]
    doc = {
        "schema": "sv-wire-panel-v1",
        "center_ff": 1,
        "target_ff": [sum(col) for col in zip(*rows.values(), strict=True)],
        "rows_ff": rows,
    }
    return (json.dumps(doc, sort_keys=True, separators=(",", ":")) + "\n").encode()


def witness(k, selected, dense=True):
    """Construct a zero-score terminal point and a dual when the limit is positive."""
    n, r, p = shape(k)
    rows, w = raw(k)
    used = set(selected)
    if not used <= rows.keys() or len(used) > k:
        raise ValueError("unknown wire or too many readings")
    limit = F(1, n)
    weights = {}
    if k == 1:
        return (limit if used else F(0)), (F(1, 2),), {v: F(2) for v in used}

    absent = {i for i in range(r) if marker(i) not in used}
    whole = {i for i in range(r) if used.issuperset(block(i, p))}
    x = [F(0)] * (r * p + 1)

    if len(absent) == 1 and absent == whole:
        star = next(iter(absent))
        for j in range(r):
            if j != star:
                x[j] = limit / (r - 1)
                weights[marker(j)] = F(r, r - 1)
        x[star] = p * limit
        for idx in range(r + 1 + star * (p - 1), r + 1 + (star + 1) * (p - 1)):
            x[idx] = limit
        weights.update({v: F(r) for v in block(star, p)})
    else:
        limit = F(0)
        if absent - whole:
            x[min(absent - whole)] = F(1, r)
        else:
            x[r] = F(1, r * (1 - len(absent)))
            for i in absent:
                x[i] = -x[r]
        # For each incomplete block, if its last wire is read, one
        # missing internal coordinate can cancel the entire final term.
        for i in range(r):
            names = block(i, p)
            if names[-1] in used and i not in whole:
                h = next(h for h, name in enumerate(names[:-1]) if name not in used)
                x[r + 1 + i * (p - 1) + h] = x[i] + x[r]
    if dense:
        correction = sum(x) / (1 + sum(w))
        x = [(v - z * correction) / (p + 1) for v, z in zip(x, w, strict=True)]
    return limit, tuple(x), weights


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("k", type=int, help="number of simultaneous readings")
    parser.add_argument(
        "--sparse", action="store_true", help="keep the sparse coordinate system"
    )
    options = parser.parse_args()
    print(example(options.k, not options.sparse).decode(), end="")
