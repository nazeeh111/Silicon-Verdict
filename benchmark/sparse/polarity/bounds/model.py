"""Exact comparisons of worst-setting losses under shared additive errors.

Inputs are one rectangular integer timing table and a same-shape table of
hashable group IDs. A group has one free offset in its closed interval.
Offsets may recur on arbitrary sources and settings. All arithmetic is exact.
"""

from fractions import Fraction as Q


def require(condition, why):
    if not condition:
        raise ValueError(why)


def lines(times, labels, choice):
    """A maximum of comparisons. Collapse parallel edges by their largest weight."""
    weights = {}
    for name, row in times.items():
        for u, v, t, x in zip(
            labels[choice], labels[name], times[choice], row, strict=True
        ):
            edge = u, v
            if edge not in weights or weights[edge] < t - x:
                weights[edge] = t - x
    return weights


def validate(times, labels, first, second, box):
    require(
        times and times.keys() == labels.keys() and first in times and second in times,
        "unrecognized source",
    )
    n = len(times[first])
    groups = set()
    for k, row in times.items():
        require(
            n > 0
            and len(row) == len(labels[k]) == n
            and all(type(y) is int for y in row),
            "integer periods and one group required per cell",
        )
        groups.update(labels[k])
    require(groups == box.keys(), "group coverage")
    for low, high in box.values():
        require(
            all(type(v) is int or isinstance(v, Q) for v in (low, high))
            and low <= high,
            "invalid exact bounds",
        )


def independent(times):
    return {j: [(j, c) for c in range(len(row))] for j, row in times.items()}


def centered(labels, radius):
    require(
        (type(radius) is int or isinstance(radius, Q)) and radius >= 0, "bad radius"
    )
    return {k: (-radius, radius) for row in labels.values() for k in row}


def pin(box, edge):
    plus, minus = edge
    low = {k: a for k, (a, _) in box.items()}
    high = {k: b for k, (_, b) in box.items()}
    if plus != minus:
        low[plus] = high[plus]
        high[minus] = low[minus]
    return low, high


def remember(memo, key, score, proof):
    if key not in memo or score > memo[key][0]:
        memo[key] = (score, proof)


def paths(weights, box, force_paths=False):
    """Index lower bounds on the second loss before and after fixing two offsets.

    A comparison w + z[u] - z[v] <= t requires z[v] >= z[u] + w - t.
    A walk gives a lower bound on t through its two end constraints.
    The same holds for a closed walk without an endpoint penalty.
    """
    base = {}
    starts = {}
    ends = {}
    paired = {}
    # A loop is independent of z. Including it in an open walk can
    # never improve both the loop bound and the shorter walk bound.
    edges = []
    for (u, v), w in weights.items():
        if u == v:
            remember(base, 0, w, (u, (u, None)))
        else:
            edges.append((u, v, w))

    def enter(first, last, weight, hops, walk):
        if first == last:
            remember(base, 0, Q(weight, hops), walk)
            return
        lo, hi = box[first]
        left, right = box[last]
        remember(base, 0, Q(weight + lo - right, hops), walk)
        remember(starts, first, Q(weight + hi - right, hops), walk)
        remember(ends, last, Q(weight + lo - left, hops), walk)
        remember(paired, (first, last), Q(weight + hi - left, hops), walk)

    sources = {u for u, _, _ in edges}
    sinks = {v for _, v, _ in edges}
    single = sources.isdisjoint(sinks)
    if single and not force_paths:
        for u, v, w in edges:
            enter(u, v, w, 1, (v, (u, None)))
        return (base[0], starts, ends, paired), True

    # Longest walks of each exact length. A simple path has < V edges.
    # Closed walks of up to V edges include every simple cycle.
    for root in box:
        current = {root: (0, (root, None))}
        for hops in range(1, len(box) + 1):
            best = {}
            for u, v, w in edges:
                if u in current:
                    remember(best, v, current[u][0] + w, u)
            if not best:
                break
            following = {}
            for v, (length, prev) in best.items():
                # Share prefixes between walks, without copying them per update.
                chain = v, current[prev][1]
                following[v] = (length, chain)
                if root == v or hops < len(box):
                    enter(root, v, length, hops, chain)
            current = following
    return (base[0], starts, ends, paired), False


def unpack(chain):
    nodes = []
    while chain is not None:
        v, chain = chain
        nodes.append(v)
    return tuple(reversed(nodes))


def lower_bound(index, edge):
    default, start, end, both = index
    u, v = edge
    if u == v:
        return default
    return max(
        (default, start.get(u, default), end.get(v, default), both.get(edge, default)),
        key=lambda p: p[0],
    )


def realize(weights, box, edge, level, single):
    """Propagate from the lower limits and retain one attaining timing table."""
    result, high = pin(box, edge)
    for _ in range(1 if single else len(box) - 1):
        changed = False
        for (u, v), w in weights.items():
            candidate = result[u] + w - level
            if result[v] < candidate:
                result[v] = candidate
                changed = True
        if not changed:
            break
    require(
        all(result[k] <= high[k] for k in result)
        and max(w + result[u] - result[v] for (u, v), w in weights.items()) == level,
        "infeasible witness",
    )
    return result


def upper(times, labels, first, second, box, *, force_paths=False):
    """Return the sharp upper bound for loss(first) - loss(second), with proof."""
    validate(times, labels, first, second, box)
    a = lines(times, labels, first)
    b = lines(times, labels, second)
    index, single = paths(b, box, force_paths)
    proof = {}
    best = None
    for edge, w in a.items():
        u, v = edge
        first_value = w if u == v else w + box[u][1] - box[v][0]
        cap, walk = lower_bound(index, edge)
        proof[edge] = unpack(walk)
        candidate = first_value - cap
        if best is None or candidate > best[0]:
            best = (candidate, edge, cap)
    limit, edge, cap = best
    witness = realize(b, box, edge, cap, single)
    return {"value": Q(limit), "offsets": witness, "walks": proof, "single": single}


def interval(times, labels, first, second, box):
    hi = upper(times, labels, first, second, box)
    lo = upper(times, labels, second, first, box)
    return -lo["value"], hi["value"]
