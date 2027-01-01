"""Exact continuum, then a finite minimax decision tree. No sampling."""

from fractions import Fraction as Q
from itertools import combinations, pairwise

from .data import ONE, digest, require, validate


def value(line, x):
    return line[0] + line[1] * x


def breaks(lines, l, h):
    for (a, b), (c, d) in combinations(lines, 2):
        if b != d:
            t = (c - a) / (b - d)
            if l < t < h:
                yield t


def pieces(points):
    points = sorted(set(points))
    if len(points) == 1:
        yield points[0], points[0]
    else:
        yield from pairwise(points)


def envelope(p, free):
    r = Q(p["local_ppm"], ONE)
    h = Q(p["shared_ppm"], ONE)
    lo, hi = 1 - h, 1 + h
    bounds = [
        [[(Q(a), b * f) for a, b in set(map(tuple, row))] for row in p["lines"]]
        for f in (1 - r, 1 + r)
    ]
    for layer, edge in zip(bounds, (lo, hi), strict=True):
        for i in free:
            layer[i] = [(max(value(t, edge) for t in layer[i]), Q(0))]
    events = {lo, hi}
    for group in bounds:
        for row in group:
            # Keep intersections that change the largest path.
            def top(x, group=row):
                return max(group, key=lambda ab: (value(ab, x), ab[1]))

            if top(lo) == top(hi):
                continue
            for x in breaks(row, lo, hi):
                peak = max(value(line, x) for line in row)
                if sum(value(line, x) == peak for line in row) > 1:
                    events.add(x)
    for a, b in pieces(events):
        yield (
            a,
            b,
            [
                [max(row, key=lambda t: value(t, (a + b) / 2)) for row in group]
                for group in bounds
            ],
        )


def closure(n, tests, state):
    # D[i,j] bounds C_i / C_j. None means no constraint.
    d = [{i: Q(1)} for i in range(n)]
    for u, bit in state:
        i, j, a, b, w, _ = tests[u]
        if bit:
            i, j, a, b = j, i, b, a
        ratio = Q(a * (ONE + w), b * ONE)
        d[i][j] = min(d[i].get(j, ratio), ratio)
    for k in range(n):
        for i, row in enumerate(d):
            if k not in row:
                continue
            for j, v in d[k].items():
                z = row[k] * v
                if j not in row or z < row[j]:
                    row[j] = z
            if row[i] < 1:
                return None
    return d


def scale(t, r):
    return t[0] * r, t[1] * r


def endpoints(partition, d):
    for l, h, (lo, hi) in partition:
        lows = [[] for _ in d]
        highs = [[] for _ in d]
        for i, row in enumerate(d):
            for j, r in row.items():
                highs[i].append(scale(hi[j], r))
                lows[j].append(scale(lo[i], 1 / r))
                # L_i <= D_ij U_j
                a, b = lo[i]
                c, f = highs[i][-1]
                if b > f:
                    h = min(h, (c - a) / (b - f))
                elif b < f:
                    l = max(l, (c - a) / (b - f))
                elif a > c:
                    l, h = 1, 0
        if h < l:
            continue
        xs = {l, h}
        for lines in lows + highs:
            xs.update(breaks(lines, l, h))
        for x in sorted(xs):
            yield (
                x,
                [max(value(t, x) for t in g) for g in lows],
                [min(value(t, x) for t in g) for g in highs],
            )


def bounds(parts, d, ranked):
    if d is None:
        return None
    worst = [None] * ranked
    found = False
    for x, lo, hi in endpoints(parts, d):
        found = True
        for i, row in enumerate(d[:ranked]):
            for j in range(ranked):
                ci = min(hi[i], row[j] * lo[j]) if j in row else hi[i]
                f = ci / lo[j]
                if worst[i] is None or f > worst[i][0]:
                    vector = [
                        max(v, ci / row[k]) if k in row else v for k, v in enumerate(lo)
                    ]
                    worst[i] = (f, x, vector)
    return worst if found else None


def more(state, u, b):
    return tuple(sorted(state + ((u, b),)))


class Solver:
    def __init__(self, p, max_nodes=30000):
        self.p = validate(p)
        self.n = len(p["names"])
        self.tests = p["tests"]
        self.ranked = p.get("ranked", self.n)
        mode = p.get("coupling", "shared")
        free_sets = (
            [()]
            if mode == "shared"
            else [range(self.n)]
            if mode == "separate"
            else [(i,) for i in range(self.n)]
        )
        self.parts = [part for free in free_sets for part in envelope(p, free)]
        self.nodes = {}
        self.optimal = {}
        self.max_nodes = max_nodes

    def node(self, s):
        if s not in self.nodes:
            require(
                len(self.nodes) < self.max_nodes,
                "search limit reached, reduce budget or test list",
            )
            self.nodes[s] = bounds(
                self.parts, closure(self.n, self.tests, s), self.ranked
            )
        return self.nodes[s]

    def available(self, s):
        used = {i for i, _ in s}
        left = self.p["budget"] - sum(self.tests[i][5] for i in used)
        return [i for i, q in enumerate(self.tests) if i not in used and q[5] <= left]

    def children(self, s, u):
        return [c for b in (0, 1) if self.node(c := more(s, u, b)) is not None]

    def stop(self, s):
        return min((v[0], i) for i, v in enumerate(self.node(s)))

    def solve(self, s=()):
        if s in self.optimal:
            return self.optimal[s]
        factor, winner = self.stop(s)
        plan = (factor, 0, 0, "choose", winner)
        if factor > 1:
            for u in self.available(s):
                children = self.children(s, u)
                if len(children) < 2:
                    continue
                below = [self.solve(c) for c in children]
                plan = min(
                    plan,
                    (
                        max(v[0] for v in below),
                        self.tests[u][5] + max(v[1] for v in below),
                        1 + sum(v[2] for v in below),
                        "test",
                        u,
                    ),
                )
                if plan[0] == 1 and plan[1] == 1:
                    break
        self.optimal[s] = plan
        return plan

    def baseline(self, greedy=False):
        if greedy:

            def descend(s):
                f = self.stop(s)[0]
                if f == 1 or not self.available(s):
                    return f
                opts = []
                for u in self.available(s):
                    todo = self.children(s, u)
                    if len(todo) == 2:
                        opts.append(
                            (
                                max(self.stop(t)[0] for t in todo),
                                self.tests[u][5],
                                u,
                                todo,
                            )
                        )
                return max(descend(x) for x in min(opts)[-1]) if opts else f

            return descend(())

        # Optimal fixed list, in ascending test index order.
        def fixed(states, start):
            ans = max(self.stop(s)[0] for s in states)
            for u in self.available(states[0]):
                if u < start:
                    continue
                cand = [c for s in states for c in self.children(s, u)]
                if len(cand) > len(states):
                    ans = min(ans, fixed(cand, u + 1))
            return ans

        return fixed([()], 0)

    def proof(self):
        optimum = self.solve()[0]

        def policy(s):
            _f, _cost, _size, mode, u = self.solve(s)
            if mode == "choose":
                return {"choose": u}
            return {
                "test": u,
                "branches": [
                    policy(t) if self.node(t := more(s, u, b)) else None for b in (0, 1)
                ],
            }

        # At a terminal state retain one concrete world against each possible choice.
        defense = {}

        def refute(s):
            key = ",".join(str(i) + "." + str(bit) for i, bit in s)
            if key in defense:
                return
            summary = self.node(s)
            require(summary and self.stop(s)[0] >= optimum, "lost lower bound")
            replies = {}
            for u in self.available(s):
                replies[str(u)] = next(
                    b
                    for b in (0, 1)
                    if self.node(t := more(s, u, b)) and self.solve(t)[0] >= optimum
                )
            if replies:
                defense[key] = {"reply": replies}
                for u, b in replies.items():
                    refute(more(s, int(u), b))
            else:
                defense[key] = {
                    "worlds": [[str(x), list(map(str, cs))] for f, x, cs in summary]
                }

        if optimum > 1:
            refute(())
        return {
            "format": "duel-1",
            "input": digest(self.p),
            "ratio": str(optimum),
            "strategy": policy(()),
            "adversary": defense,
        }
