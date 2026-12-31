"""Search only. Every witness produced here needs a separate exact check."""

from .bounds import require


def locate(rows, t, selection):
    """A bounded-variable tableau with only as many rows as chosen probes."""
    touched = sorted(set().union(*(rows[k] for k in selection)))
    cols = len(touched)
    start = []
    for k in selection:
        exclusive = [
            j
            for j in touched
            if j in rows[k] and all(j not in rows[x] for x in selection if x != k)
        ]
        require(exclusive, "no private starting vector")
        start.append(max(exclusive, key=lambda j: abs(rows[k][j])))
    base = [touched.index(j) for j in start]
    norm = [rows[k][j] for k, j in zip(selection, start, strict=True)]
    table = [
        [rows[k].get(j, 0) / w for j in touched]
        for k, w in zip(selection, norm, strict=True)
    ]
    target = max(abs(t.get(j, 0)) for j in touched)
    cost = [t.get(j, 0) / target for j in touched]
    q = [
        v - sum(cost[i] * r[j] for i, r in zip(base, table, strict=True))
        for j, v in enumerate(cost)
    ]
    x = [0 if j in base else (1 if v >= 0 else -1) for j, v in enumerate(q)]
    for trial in range(1000):
        solution = [-sum(v * b for v, b in zip(r, x, strict=True)) for r in table]
        bad = [j for j, v in enumerate(solution) if abs(v) > 1.000000001]
        if not bad:
            for index, val in zip(base, solution, strict=True):
                x[index] = val
            weights = {
                k: t.get(v, 0) / rows[k][v]
                - q[touched.index(v)] * (target / rows[k][v])
                for k, v in zip(selection, start, strict=True)
            }
            return dict(zip(touched, x, strict=True)), weights, trial
        i = min(bad, key=lambda ix: (-abs(solution[ix]), base[ix]))
        sign = -1 if solution[i] > 0 else 1
        r = table[i]
        possible = [
            (max(0.0, q[j] / (r[j] * sign)), -abs(r[j]), j)
            for j in range(cols)
            if x[j] * sign * r[j] > 1e-10
        ]
        require(possible, "no entering column")
        _, _, j = min(possible)
        x[base[i]] = -sign
        base[i] = j
        x[j] = 0
        pivot = [z / r[j] for z in r]
        for k, v in enumerate(table):
            if k != i and v[j]:
                h = v[j]
                table[k] = [w - h * u for w, u in zip(v, pivot, strict=True)]
        table[i] = pivot
        h = q[j]
        q = [w - h * u for w, u in zip(q, pivot, strict=True)]
    raise ValueError("search failed to supply a candidate")
