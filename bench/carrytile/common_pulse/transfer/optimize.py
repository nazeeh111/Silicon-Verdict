"""Exact weighted coverage for one or two separating requests per interval."""

from bisect import bisect_left, bisect_right
from collections import Counter


class Coverage:
    def __init__(self, intervals, demand, start, step):
        if not (type(start) is int and start > 0 and type(step) is int and step > 0
                and type(demand) is int and demand in (1, 2)):
            raise ValueError("invalid request grid")
        self.demand, self.start, self.step = demand, start, step
        weights = Counter()
        for a, b, w in intervals:
            if any(type(n) is not int for n in (a, b, w)) or w <= 0 or a < start or a > b:
                raise ValueError("invalid weighted interval")
            if b - a >= step * (demand - 1):
                weights[a, b] += w
        self.intervals = sorted(weights.items())
        self.left = sorted({a for a, _ in weights})
        self.right = sorted({b for _, b in weights})
        # T[i,j] is the total weight containing [p,q], where i counts
        # left endpoints <= p and j counts right endpoints < q.
        table = [[0] * (len(self.right) + 1) for _ in range(len(self.left) + 1)]
        for (a, b), w in self.intervals:
            table[bisect_right(self.left, a)][bisect_left(self.right, b)] += w
        for i in range(1, len(table)):
            weight = 0
            for j in range(len(self.right) - 1, -1, -1):
                weight += table[i][j]
                table[i][j] = weight + table[i - 1][j]
        self.table = table

    def score(self, levels):
        if not (levels and levels[0] >= self.start
                and all(type(x) is int for x in levels)
                and all(b - a >= self.step for a, b in zip(levels, levels[1:]))):
            raise ValueError("invalid spacing")
        return sum(w for (a, b), w in self.intervals
                   if sum(a <= x <= b for x in levels) >= self.demand)

    def free(self, budget):
        """Maximize the covered weight, then minimize the tuple lexicographically."""
        if type(budget) is not int or not 1 <= budget <= 64:
            raise ValueError("invalid number of levels")
        # At the earliest optimum each request starts a window or is as
        # early as possible after its predecessor. Padding obeys this too.
        bases = sorted({self.start, *self.left})
        bases_set = set(bases)
        left = self.left
        right = self.right
        costs = self.table
        # States end at a given last request. Each record holds the bucket
        # of the penultimate request, accumulated gain and actual path.
        states = {}
        for x in bases:
            value = costs[bisect_right(left, x)][bisect_left(right, x)] if self.demand == 1 else 0
            states[x] = [(0, value, (x,))]
        for _ in range(1, budget):
            new = {}
            available = sorted(states)
            end_points = sorted(set(bases) | {x + self.step for x in available})
            for y in end_points:
                j = bisect_left(right, y)
                upto = y - self.step
                if y in bases_set:
                    candidates = available[:bisect_right(available, upto)]
                else:
                    candidates = (upto,)
                front = []
                own = costs[bisect_right(left, y)][j]
                for x in candidates:
                    bucket = bisect_right(left, x)
                    intersection = costs[bucket][j]
                    if self.demand == 1:
                        _, score, prefix = states[x][0]
                        candidate = score + own - intersection
                    else:
                        # Newly covered windows include x and y and exclude
                        # the point before x. A window scores at most once.
                        candidate, prefix = -1, None
                        for older, score, path in states[x]:
                            n = score + intersection - costs[older][j]
                            if n > candidate or (n == candidate and path < prefix):
                                candidate, prefix = n, path
                    # With y fixed an earlier x incurs no greater subtraction
                    # at any next level. Preserve the tie rule when pruning.
                    if front:
                        last_bucket, previous, route = front[-1]
                        if candidate < previous or (candidate == previous and prefix >= route[:-1]):
                            continue
                        if self.demand == 1 or bucket == last_bucket:
                            front.pop()
                    front.append((bucket, candidate, (*prefix, y)))
                if front:
                    new[y] = front
            states = new
        neg, answer = min((-score, path) for v in states.values() for _, score, path in v)
        if self.score(answer) != -neg:
            raise ArithmeticError("incorrect free-grid weight")
        return -neg, answer

    def uniform(self, budget):
        """Exact maximum with ties by spacing and then by starting point."""
        if type(budget) is not int or not 2 <= budget <= 8:
            raise ValueError("invalid uniform budget")
        k = self.demand
        records = {(self.step, self.start)}
        # At the minimum step s, the earliest maximizing start is either
        # the minimum start or a left endpoint translated by a level index.
        for left in self.left:
            for p in range(budget - k + 1):
                records.add((self.step, max(self.start, left - p * self.step)))
        # Otherwise two assigned blocks of k levels force the spacing
        # from below. The residual rounding slack is strictly less than h.
        for later in range(k, budget - k + 1):
            for first in range(later - k + 1):
                h = later - first - k + 1
                for a in self.left:
                    for b in self.right:
                        if a - b <= h * self.step:
                            break
                        s = (a - b + h - 1) // h
                        lo = max(self.start, a - later * s)
                        hi = b - (first + k - 1) * s
                        for start in range(lo, hi + 1):
                            records.add((s, start))
        best = None
        for s, x in records:
            levels = tuple(x + j * s for j in range(budget))
            value = 0
            for j in range(k - 1, budget):
                column = bisect_left(self.right, levels[j])
                value += self.table[bisect_right(self.left, levels[j - k + 1])][column]
                if j >= k:
                    value -= self.table[bisect_right(self.left, levels[j - k])][column]
            criterion = -value, s, x
            if best is None or criterion < best:
                best = criterion
        weight, s, start = best
        levels = tuple(start + i * s for i in range(budget))
        if self.score(levels) != -weight:
            raise ArithmeticError("incorrect uniform-grid weight")
        return -weight, levels
