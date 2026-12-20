"""Maximum-area independent subset of the union of two legal rectangular fills."""

import itertools
from collections import defaultdict, deque

from manufacturing.records import require


def area(r):
    return (r[2] - r[0]) * (r[3] - r[1])


def measure(boxes):
    return sum(map(area, boxes))


def conflict(a, b):
    dx = max(0, a[0] - b[2], b[0] - a[2])
    dy = max(0, a[1] - b[3], b[1] - a[3])
    return dx * dx + dy * dy < 420 * 420


def buckets(r, pad):
    for i in range((r[0] - pad) // 4096, (r[2] + pad) // 4096 + 1):
        for j in range((r[1] - pad) // 4096, (r[3] + pad) // 4096 + 1):
            yield i, j


def edges(left, right, *, square_gap=None):
    require(square_gap in (None, 425, 600), "unrecognized halo")
    index = defaultdict(list)
    for j, b in enumerate(right):
        for bin_ in buckets(b, 0):
            index[bin_].append(j)
    for i, a in enumerate(left):
        for j in sorted(
            {v for key in buckets(a, square_gap or 420) for v in index.get(key, ())}
        ):
            b = right[j]
            if square_gap is None:
                blocked = conflict(a, b)
            else:
                blocked = (
                    max(a[0] - b[2], b[0] - a[2], a[1] - b[3], b[1] - a[3]) < square_gap
                )
            if blocked:
                yield i, j


def verify(boxes, metal, w, h, *, setback=420):
    require(setback in (420, 210, 105), "undeclared boundary condition")
    require(
        all(
            setback <= a < c <= w - setback
            and setback <= b < d <= h - setback
            and 1000 <= c - a <= 5000
            and 1000 <= d - b <= 5000
            and all(v % 5 == 0 for v in (a, b, c, d))
            for a, b, c, d in boxes
        ),
        "fill shape limits",
    )
    require(all(i == j for i, j in edges(boxes, boxes)), "fill separation")
    require(next(edges(boxes, metal), None) is None, "wire separation")


def merge(a, b, *, square_gap=None):
    # A conflict edge costs more than throwing away both complete fills.
    total = measure(a) + measure(b)
    graph = [{} for _ in range(len(a) + len(b) + 2)]
    src = len(graph) - 2
    sink = src + 1

    def add(i, j, z):
        graph[i][j] = z
        graph[j][i] = 0

    for i, r in enumerate(a):
        add(src, i, area(r))
    for j, r in enumerate(b):
        add(j + len(a), sink, area(r))
    links = list(edges(a, b, square_gap=square_gap))
    for i, j in links:
        add(i, j + len(a), total + 1)
    flow = 0
    while True:
        dist = [-1] * len(graph)
        dist[src] = 0
        q = deque([src])
        while q:
            i = q.popleft()
            for j, z in graph[i].items():
                if z and dist[j] < 0:
                    dist[j] = dist[i] + 1
                    q.append(j)
        if dist[sink] < 0:
            break
        nexts = [
            [j for j, z in row.items() if z > 0 and dist[j] == dist[i] + 1]
            for i, row in enumerate(graph)
        ]
        # Find augmenting paths without recursion or floating point.
        path = [src]
        while path:
            i = path[-1]
            if i == sink:
                arcs = list(itertools.pairwise(path))
                amount = min(graph[u][v] for u, v in arcs)
                for u, v in arcs:
                    graph[u][v] -= amount
                    graph[v][u] += amount
                flow += amount
                path = [src]
            elif nexts[i] and graph[i][nexts[i][-1]] > 0:
                path.append(nexts[i][-1])
            elif nexts[i]:
                nexts[i].pop()
            else:
                path.pop()
                if path:
                    nexts[path[-1]].pop()
    # Complement of the minimum vertex cover from the last residual BFS.
    left = {i for i in range(len(a)) if dist[i] >= 0}
    right = {j for j in range(len(b)) if dist[len(a) + j] < 0}
    require(not any(i in left and j in right for i, j in links), "conflict in cut")
    out = sorted([a[i] for i in left] + [b[j] for j in right])
    require(
        measure(out) == total - flow >= max(measure(a), measure(b)),
        "flow and cut disagree",
    )
    return out


def combine(candidates):
    best = []
    history = []
    for _ in range(3):
        initial = measure(best)
        for items in candidates:
            proposal = merge(best, items)
            if measure(proposal) > measure(best):
                best = proposal
            history.append(measure(best))
        if initial == measure(best):
            break
    return best, history
