"""Maximum-area certificates for the two finite pools, independent of the placer."""

from bisect import bisect_left
from collections import defaultdict, deque

from manufacturing.records import require


def area(r):
    x, y, u, v = r
    return (u - x) * (v - y)


def apart(a, b):
    dx = max(a[0] - b[2], b[0] - a[2], 0)
    dy = max(a[1] - b[3], b[1] - a[3], 0)
    return dx * dx + dy * dy >= 176400


def links(a, b):
    # All candidate sides are at most 5000 nm. Do not use this index for
    # conductors, which can extend much farther back from a search point.
    require(
        a == sorted(a)
        and b == sorted(b)
        and all(0 < r[2] - r[0] <= 5000 for r in a + b),
        "order or oversized island",
    )
    starts = [v[0] for v in b]
    for i, x in enumerate(a):
        low = bisect_left(starts, x[0] - 5420)
        high = bisect_left(starts, x[2] + 420)
        for j in range(low, high):
            if not apart(x, b[j]):
                yield i, j


def weights(left, right):
    """Pack integer charges on conflicting pairs by alternating paths."""
    n = len(left)
    remain = [area(r) for r in left + right]
    graph = defaultdict(list)
    charge = defaultdict(int)
    for i, j in links(left, right):
        j += n
        graph[i].append(j)
        graph[j].append(i)
        delta = min(remain[i], remain[j])
        charge[i, j] += delta
        remain[i] -= delta
        remain[j] -= delta
    while True:
        prev = {i: None for i in range(n) if remain[i]}
        queue = deque(prev)
        last = None
        while queue and last is None:
            u = queue.popleft()
            for v in graph[u]:
                if v in prev or (u >= n and not charge[v, u]):
                    continue
                prev[v] = u
                if v >= n and remain[v]:
                    last = v
                    break
                queue.append(v)
        if last is None:
            break
        path = [last]
        while prev[path[-1]] is not None:
            path.append(prev[path[-1]])
        # From sink to source the alternating path first increases a charge.
        room = [remain[last], remain[path[-1]]]
        room.extend(charge[path[i], path[i + 1]] for i in range(1, len(path) - 1, 2))
        delta = min(room)
        require(delta > 0, "zero augment")
        for i in range(0, len(path), 2):
            charge[path[i + 1], path[i]] += delta
            if i + 2 < len(path):
                charge[path[i + 1], path[i + 2]] -= delta
        remain[last] -= delta
        remain[path[-1]] -= delta
    return [[i, j - n, w] for (i, j), w in sorted(charge.items()) if w]


def verify(a, b, chosen, certificate):
    """A feasible arrangement attains a valid upper bound on these candidates."""
    require(chosen == sorted(set(chosen)) and set(chosen) <= set(a + b), "outside pool")
    require(
        all(i == j for i, j in links(chosen, chosen)), "infeasible candidate or overlap"
    )
    capacity = [[area(r) for r in side] for side in (a, b)]
    original = sum(map(sum, capacity))
    loss = 0
    for i, j, x in certificate:
        require(
            all(type(t) is int for t in (i, j, x))
            and 0 <= i < len(a)
            and 0 <= j < len(b)
            and x > 0
            and not apart(a[i], b[j]),
            "invalid conflict charge",
        )
        capacity[0][i] -= x
        capacity[1][j] -= x
        require(capacity[0][i] >= 0 and capacity[1][j] >= 0, "charge exceeds area")
        loss += x
    # At least one endpoint of each charged edge must be lost. The sum
    # charged to a lost vertex never exceeds its own area.
    actual = sum(map(area, chosen))
    require(original - loss == actual, "unclosed dual gap")
    return actual
