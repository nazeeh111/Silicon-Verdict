"""Exact multi-terminal energy forms with a checkable elimination witness.

Use signed changes on active terminals and zero change on all other device
nodes. Entries store coefficients of x_i*x_j once, including both cross terms.
"""

from collections import defaultdict
from fractions import Fraction as Q
from itertools import combinations

from manufacturing.loading import rational
from manufacturing.records import require

NAMES = ("incident", "diagonal", "ground", "lower", "upper", "full")


def add(target, source, weight):
    for k, v in source.items():
        new = target.get(k, 0) + v * weight
        if new:
            target[k] = new
        elif k in target:
            del target[k]


def square(dst, vec, weight):
    """Accumulate weight * (sum_i vec[i]*x[i])^2."""
    for i, v in vec.items():
        dst[i, i] += weight * v * v
    for (i, a), (j, b) in combinations(sorted(vec.items()), 2):
        dst[i, j] += 2 * weight * a * b


def expand(model):
    labels = model["floating"]
    names = sorted(model["sources"])
    n = len(labels)
    size = len(names)
    require(
        size > 0
        and len(set(labels)) == n == len(model["diagonal"])
        and labels == sorted(labels),
        "floating labels",
    )
    diag = list(model["diagonal"])
    require(all(type(x) is int and x >= 0 for x in diag), "diagonal signs")
    edges = [{} for _ in labels]
    couplings = [{} for _ in labels]
    fixed = defaultdict(int)
    for a, b, c in model["mutual"]:
        require(
            type(a) is type(b) is type(c) is int
            and 0 <= a < b < n
            and c > 0
            and b not in edges[a],
            "invalid floating edge",
        )
        edges[a][b] = edges[b][a] = c
    remainder = []
    for j, key in enumerate(names):
        total, links = model["sources"][key]
        require(type(total) is int and total >= 0, "active load")
        fixed[j, j] = total
        remainder.append(total)
        for a, c in links:
            require(
                type(a) is type(c) is int
                and 0 <= a < n
                and c > 0
                and j not in couplings[a],
                "terminal link",
            )
            couplings[a][j] = c
            remainder[j] -= c
    for a, b, c in model["direct"]:
        require(
            type(a) is type(b) is type(c) is int
            and 0 <= a < b < size
            and c > 0
            and (a, b) not in fixed,
            "invalid active edge",
        )
        fixed[a, b] = -2 * c
        remainder[a] -= c
        remainder[b] -= c
    require(min(remainder) >= 0, "negative terminal shunt")
    for d, links, ports in zip(diag, edges, couplings, strict=True):
        require(
            d >= sum(links.values()) + sum(ports.values()), "negative floating shunt"
        )
    return fixed, diag, edges, couplings


def eliminate(ground, d, adj, ports):
    """Eliminate in ascending order and recover every floating voltage column."""
    result = defaultdict(Q, ground)
    diagonal = list(map(Q, d))
    inner = [dict(q) for q in adj]
    boundary = [dict(q) for q in ports]
    for node, links in enumerate(inner):
        pivot = diagonal[node]
        require(pivot >= 0, "negative pivot")
        border = boundary[node]
        if not pivot:
            require(not links and not border, "singular pivot with an incident edge")
            continue
        square(result, border, -1 / pivot)
        for i, w in links.items():
            require(i > node and inner[i].pop(node) == w, "wrong elimination order")
            diagonal[i] -= w * w / pivot
            add(boundary[i], border, w / pivot)
        for (i, a), (j, b) in combinations(links.items(), 2):
            inner[i][j] = inner[j][i] = inner[i].get(j, 0) + a * b / pivot
    solution = [{} for _ in inner]
    for k in reversed(range(len(inner))):
        if diagonal[k]:
            add(solution[k], boundary[k], 1 / diagonal[k])
            for i, v in inner[k].items():
                add(solution[k], solution[i], v / diagonal[k])
    return dict(result), solution


def witness(ground, d, adj, ports, full, solution):
    """Kirchhoff on every free row, followed by exact terminal charge identities."""
    require(len(solution) == len(d), "incomplete floating basis")
    expected = defaultdict(Q, ground)
    for k, row in enumerate(solution):
        require(
            all(isinstance(w, (int, Q)) and w > 0 for w in row.values())
            and sum(row.values()) <= 1,
            "floating maximum principle",
        )
        residual = {j: w * d[k] for j, w in row.items() if d[k]}
        for i, v in adj[k].items():
            add(residual, solution[i], -v)
        require(residual == ports[k], "nonharmonic basis")
        # x' times terminal charge, assembled directly from input links.
        for j, v in ports[k].items():
            for i, w in row.items():
                expected[min(i, j), max(i, j)] -= v * w
    require(
        dict(expected) == dict(full), "terminal charge does not reproduce the full form"
    )


def derive(model):
    fixed, d, adj, ports = expand(model)
    incident = {ij: v for ij, v in fixed.items() if ij[0] == ij[1]}
    full, harmonic = eliminate(fixed, d, adj, ports)
    witness(fixed, d, adj, ports, full, harmonic)
    diag = {ij: v for ij, v in full.items() if ij[0] == ij[1]}
    independent = rational.reduce_network(model)
    require(
        [diag[i, i] for i in range(len(independent))]
        == [independent[k] for k in sorted(independent)],
        "independent diagonal",
    )
    low = defaultdict(Q, fixed)
    star = [{} for _ in d]
    for k, links in enumerate(ports):
        weight = d[k] - sum(adj[k].values())
        if weight:
            square(low, links, -Q(1, weight))
            star[k] = {i: Q(v, weight) for i, v in links.items()}
        else:
            require(not links, "floating star denominator")
    high = defaultdict(Q, low)
    for a, b, c in model["mutual"]:
        v = star[a].copy()
        add(v, star[b], -1)
        square(high, v, c)
    return {
        name: {ij: Q(c) for ij, c in m.items() if c}
        for name, m in zip(NAMES, (incident, diag, fixed, low, high, full), strict=True)
    }


def evaluate(form, x):
    return sum((v * x[i] * x[j] for (i, j), v in form.items() if x[i] and x[j]), Q(0))


def direct(model, x, y):
    """A second implementation of the quadratic expression on the printed graph."""
    charge = Q(0)
    for i, name in enumerate(sorted(model["sources"])):
        total, links = model["sources"][name]
        charge += total * x[i] ** 2
        for j, w in links:
            charge -= 2 * w * x[i] * y[j]
    charge += sum(d * a * a for d, a in zip(model["diagonal"], y, strict=True))
    for a, b, c in model["direct"]:
        charge -= 2 * c * x[a] * x[b]
    for a, b, c in model["mutual"]:
        charge -= 2 * c * y[a] * y[b]
    return charge
