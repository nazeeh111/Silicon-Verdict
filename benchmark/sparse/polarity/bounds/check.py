"""Independent exact verifier for a shared-error sensitivity certificate.

The checker contains no path search or optimization code. All periods and
intervals, not just the sign of the answer, are checked using rational arithmetic.
"""

from fractions import Fraction as Q
from itertools import pairwise


def check(ok, why):
    if not ok:
        raise ValueError(why)


def verify(times, ids, a, b, box, result):
    value = result["value"]
    offsets = result["offsets"]
    walks = result["walks"]
    n = len(times[a])
    check(
        n > 0 and a in times and b in times and times.keys() == ids.keys(),
        "source list",
    )
    check(
        all(
            len(times[k]) == len(ids[k]) == n and all(type(x) is int for x in times[k])
            for k in times
        ),
        "shape",
    )
    check(
        {x for row in ids.values() for x in row} == box.keys() == offsets.keys(),
        "group coverage",
    )
    for g, (lo, hi) in box.items():
        check(
            all(type(x) in (int, Q) for x in (lo, hi, offsets[g], value))
            and lo <= offsets[g] <= hi,
            "offset outside bounds",
        )
    table = {
        k: [t + offsets[g] for t, g in zip(row, ids[k], strict=True)]
        for k, row in times.items()
    }
    minima = list(map(min, zip(*table.values(), strict=True)))

    def loss(k):
        return max(x - y for x, y in zip(table[k], minima, strict=True))

    check(loss(a) - loss(b) == value, "unattained value")

    available = {}
    terms = {}
    for i in range(n):
        for name in times:
            v = ids[name][i]
            for source, target in ((a, terms), (b, available)):
                arc = (ids[source][i], v)
                target.setdefault(arc, []).append(times[source][i] - times[name][i])
    check(terms.keys() == walks.keys(), "omitted comparison")
    weights = {k: max(w) for k, w in available.items()}
    for edge, choices in terms.items():
        u, v = edge
        path = walks[edge]
        check(2 <= len(path) <= len(box) + 1, "walk length")
        check(all(pair in weights for pair in pairwise(path)), "unknown comparison")
        amount = sum(weights[pair] for pair in pairwise(path))
        start, end = path[0], path[-1]
        if start != end:
            first = box[start][int(u != v and start == u)]
            last = box[end][int(u == v or end != v)]
            amount += first - last
        floor = Q(amount, len(path) - 1)
        gain = box[u][1] - box[v][0] if u != v else 0
        # Fixing a positive (negative) coordinate to its upper (lower)
        # endpoint improves this branch by at least any increase of loss(b).
        check(max(choices) + gain - floor <= value, "upper proof too weak")
    return Q(value)
