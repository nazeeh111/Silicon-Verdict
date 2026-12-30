"""Exact planning. All settings are shared across the portfolio of tests.

Selecting a setting incurs one unit of cost. A case only earns its integer weight
when EVERY one of its required windows contains at least one chosen setting.
"""

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from .records import require, windows


def gaps(named):
    """A complete cover and a pairwise disjoint lower bound of equal size."""
    solution = []
    for hi, lo, owner in sorted((hi, lo, key) for key, (lo, hi) in named):
        if not solution or solution[-1][1] < lo:
            solution.append((lo, hi, owner))
    return tuple(solution)


def universe(candidates, grid, jitter):
    result = {}
    for c in candidates:
        intervals = windows(c, grid, jitter)
        if intervals:
            result[c.trial.id] = (intervals, c.trial.weight)
    return result


def cover(jobs, keep=()):
    return gaps(
        ((case, i), b)
        for case, (paths, _) in jobs.items()
        for i, b in enumerate(paths)
        if not any(b[0] <= t <= b[1] for t in keep)
    )


def signature(rows):
    """Combine identical obligations including ones which just became identical."""
    weights = Counter()
    for intervals, value in rows:
        weights[tuple(sorted(set(intervals)))] += value
    return tuple(sorted(weights.items()))


def better(result):
    value, points = result
    return -value, len(points), points


def solve(jobs, budget, keep=()):
    """Previously programmed settings count even when they give no new coverage."""
    if not keep:
        return flexible(jobs, budget)
    require(budget is None or budget >= len(keep), "retained settings exceed budget")
    remaining = {}
    credit = 0
    for tag, (seq, w) in jobs.items():
        unpaid = tuple((a, b) for a, b in seq if not any(a <= t <= b for t in keep))
        if unpaid:
            remaining[tag] = (unpaid, w)
        else:
            credit += w
    value, points = flexible(remaining, None if budget is None else budget - len(keep))
    return credit + value, tuple(sorted(keep + points))


def flexible(jobs, budget):
    """Take the first deadline or retire every case that requires it.

    Any useful point before the first deadline can move there. No interval
    containing the old point ends sooner. If omitting it, all cases with a
    window ending there must be abandoned, including their other obligations.
    Each branch removes at least one distinct deadline. Use an explicit stack
    to avoid Python's recursion limit on large input panels.
    """
    all_hits = cover(jobs)
    if budget is None or budget >= len(all_hits):
        return sum(weight for _, weight in jobs.values()), tuple(
            b for _, b, _ in all_hits
        )
    if budget <= 0:
        return 0, ()

    @lru_cache(maxsize=16384)
    def need(intervals):
        return len(gaps(enumerate(intervals)))

    def state(rows, cap):
        return (signature((path, w) for path, w in rows if need(path) <= cap), cap)

    initial = state(jobs.values(), budget)
    # A state contains unpaid cases only. All rewards for completed cases
    # have been credited on the edge to it, outside its memoized score.
    memo = {}
    stack = [(initial, None)]
    while stack:
        key, branch = stack.pop()
        if key in memo:
            continue
        rows, k = key
        if branch:
            take, skip, pay, end = branch
            value, points = memo[take]
            memo[key] = min((pay + value, (end, *points)), memo[skip], key=better)
            continue
        whole = gaps(((), b) for seq, _ in rows for b in seq)
        if len(whole) <= k:
            memo[key] = sum(w for _, w in rows), tuple(r for _, r, _ in whole)
            continue
        end = whole[0][1]
        pay = 0
        yes, no = [], []
        for seq, w in rows:
            left = tuple((a, b) for a, b in seq if a > end)
            if left:
                yes.append((left, w))
            else:
                pay += w
            if all(b > end for _, b in seq):
                no.append((seq, w))
        take, skip = state(yes, k - 1), (tuple(no), k)
        stack.extend([(key, (take, skip, pay, end)), (skip, None), (take, None)])
    return memo[initial]


def score(jobs, points):
    return sum(
        w
        for seq, w in jobs.values()
        if all(any(a <= p <= b for p in points) for a, b in seq)
    )


@dataclass(frozen=True)
class Plan:
    points: tuple
    value: int
    tolerance: int | None
    next_value: int | None
    minimum: tuple


def optimize(candidates, protocol, budget=None):
    require(
        budget is None or type(budget) is int and budget >= 0,
        "nonnegative setting budget required",
    )
    base = universe(candidates, protocol.grid, protocol.delivery)
    keep = protocol.keep
    minimum = cover(base, keep)
    value, points = solve(base, budget, keep)
    require(value == score(base, points), "schedule and earned credit disagree")
    if not value:
        return Plan(keep, 0, None, None, minimum)
    # Keep the maximum score AND the smallest setting count. Search for
    # the last integer-fs tolerance achieving both, allowing the cases to change.
    lo = protocol.delivery
    hi = 1 + max(
        min((b.high - b.low) // 2 for b in c.bounds)
        for c in candidates
        if c.trial.id in base
    )
    cap = len(points)

    def at(jitter):
        jobs = universe(candidates, protocol.grid, jitter)
        available = sum(w for _, w in jobs.values())
        if available < value or (
            available == value and len(cover(jobs, keep)) + len(keep) > cap
        ):
            return 0, ()
        return solve(jobs, cap, keep)

    while hi > lo + 1:
        mid = (lo + hi) // 2
        new, settings = at(mid)
        if new == value:
            lo, points = mid, settings
        else:
            hi = mid
    lower = universe(candidates, protocol.grid, lo)
    upper = universe(candidates, protocol.grid, hi)
    next_value, _ = solve(upper, cap, keep)
    require(
        len(points) == cap
        and score(base, points) == score(lower, points) == value > next_value,
        "delivery limit disagrees with direct replay",
    )
    return Plan(points, value, lo, next_value, minimum)


def nearest(bound, grid):
    """Find maximum symmetric delivery tolerance. Negative means even zero fails."""
    middle = (bound.low + bound.high) // 2
    opts = []
    for low, high, index in [(grid.first, middle, 1), (middle + 1, grid.last, 0)]:
        pair = grid.clip(low, high)
        if pair:
            tick = pair[index]
            opts.append((min(tick - bound.low, bound.high - tick), -tick))
    margin, neg = max(opts)
    return -neg, margin
