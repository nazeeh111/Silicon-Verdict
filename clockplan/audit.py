"""Independent feasibility and optimality audit. No imports from the optimizer.

The CSV reader and record types are shared. This reader compares all lane pairs,
checks clock membership separately, and searches over *sets of complete cases*.
"""

from bisect import bisect_left, bisect_right
from collections import Counter
from itertools import product

from .records import require


def interval_from_reader(lo, hi, p):
    """Use direct monotone evaluations in both directions, without inverting by formula."""
    if p.rate is None:
        return lo, hi - 1
    unit = 1000000
    radius = 2 * ((unit + p.rate - 1) // p.rate) + p.guard + 2
    a, b = lo - 1, lo + radius
    while b - a > 1:
        x = (a + b) // 2
        if ((x * p.rate + unit - 1) // unit - 2) * unit >= (lo + p.guard) * p.rate:
            b = x
        else:
            a = x
    start = b
    a, b = hi - radius, hi
    while b - a > 1:
        x = (a + b) // 2
        if (x * p.rate // unit + 2) * unit < (hi - p.guard) * p.rate:
            a = x
        else:
            b = x
    return start, a


def limits(trial, p):
    groups = {}
    winners = []
    problems = []
    for run in trial.runs:
        data = [a for a in run.lanes if a.method != "control"]
        for a in run.lanes:
            tag = run.label + "/" + a.lane
            if a.hold is None:
                if not p.setup_only:
                    problems.append((tag, "hold unknown"))
            elif a.hold < 0:
                problems.append((tag, "negative hold slack"))
            if a.bit is not None:

                def symbol(word, pos=a.bit):
                    return (word // (2**pos)) % 2

                if symbol(a.before) == symbol(a.after):
                    problems.append((tag, "no transition"))
                if symbol(a.held) == symbol(a.after):
                    problems.append((tag, "hidden missed write"))
        sides = sorted({a.method for a in data})
        wins = [
            side
            for side in sides
            if all(
                a.setup < b.setup
                for a, b in product(data, repeat=2)
                if a.method == side and b.method != side
            )
        ]
        if not wins:
            problems.append((run.label, "tied or interleaved copies"))
            winners.append(None)
            continue
        (winner,) = wins
        winners.append(winner)
        low, high = groups.setdefault("common" if p.common else run.clock, ({}, {}))
        for a in run.lanes:
            if a.method in (winner, "control"):
                low[run.label + "/" + a.lane] = a.setup + p.model
            else:
                high[run.label + "/" + a.lane] = a.setup - p.model - 1
    if p.reversal and len(set(winners)) == 1 and None not in winners:
        problems.append((trial.id, "no ranking reversal"))
    expected = []
    for key, (low, high) in sorted(groups.items()):
        f = max(low, key=lambda label: (low[label], label))
        s = min(high, key=lambda label: (high[label], label))
        left, right = interval_from_reader(low[f], high[s] + 1, p)
        expected.append((key, left, right, f, s))
    return tuple(winners), tuple(problems), tuple(expected)


def allowed(grid, left, right):
    if grid.menu:
        i = bisect_left(grid.menu, left)
        j = bisect_right(grid.menu, right) - 1
        return None if i > j else (grid.menu[i], grid.menu[j])
    a, b = max(grid.first, left), min(grid.last, right)
    a += (grid.first - a) % grid.step
    b -= (b - grid.first) % grid.step
    return (a, b) if a <= b else None


def inputs(candidates, p):
    catalog = {}
    for c in candidates:
        order, problems, expected = limits(c.trial, p)
        obtained = tuple((b.clock, b.low, b.high, b.passes, b.misses) for b in c.bounds)
        require(
            order == c.winners and problems == c.problems and obtained == expected,
            "lane audit failed at " + c.trial.id,
        )
        if not problems:
            catalog[c.trial.id] = (c.trial.weight, expected)
    return catalog


def eligible(catalog, grid, error):
    results = {}
    for key, (weight, tests) in catalog.items():
        rows = tuple(allowed(grid, lo + error, hi - error) for _, lo, hi, _, _ in tests)
        if None not in rows:
            results[key] = rows, weight
    return results


def support(jobs, ticks):
    return {
        tag: weight
        for tag, (seq, weight) in jobs.items()
        if all(any(lo <= x <= hi for x in ticks) for lo, hi in seq)
    }


def separation(rows, cap):
    # Sweep from largest left endpoint. Each next selected interval
    # lies strictly to the left of all previous selected intervals.
    last = None
    who = []
    for a, b, i in rows:
        if last is None or b < last:
            who.append(i)
            if len(who) > cap:
                return who
            last = a
    return []


def possible(jobs, cap, needed, keep=()):
    """Could any collection with this much weight fit?

    A chain of cap+1 disjoint intervals forces one of the owning cases
    to be absent. Branch on which owner is absent. Identical collections
    of windows must gain or lose credit together.
    """
    cap -= len(keep)
    if cap < 0:
        return False
    grouped = Counter()
    for seq, w in jobs.values():
        rows = []
        for a, b in seq:
            j = bisect_left(keep, a)
            if j == len(keep) or keep[j] > b:
                rows.append((a, b))
        if rows:
            grouped[tuple(sorted(set(rows), reverse=True))] += w
        else:
            needed -= w
    if needed <= 0:
        return True
    if cap == 0:
        return False
    records = [
        (seq, w)
        for seq, w in grouped.items()
        if not separation(((a, b, 0) for a, b in seq), cap)
    ]
    weights = [w for _, w in records]
    total = sum(weights)
    if total < needed:
        return False
    ordered = sorted(
        ((a, b, i) for i, (seq, _) in enumerate(records) for a, b in seq), reverse=True
    )
    stack = [(0, total)]
    rejected = set()
    while stack:
        omit, mass = stack.pop()
        if omit in rejected:
            continue
        chain = separation((r for r in ordered if not (omit >> r[2]) & 1), cap)
        if not chain:
            return True
        rejected.add(omit)
        for i in sorted(set(chain), key=weights.__getitem__, reverse=True):
            if mass - weights[i] >= needed:
                stack.append((omit | (1 << i), mass - weights[i]))
    return False


def check(candidates, protocol, budget, answer):
    catalog = inputs(candidates, protocol)
    clock = protocol.grid
    t = answer.points
    require(
        t == tuple(sorted(set(t))) and all(allowed(clock, k, k) == (k, k) for k in t),
        "illegal clock",
    )
    require(budget is None or len(t) <= budget, "budget exceeded")
    keep = protocol.keep
    require(set(keep) <= set(t), "lost a retained request")
    jobs = eligible(catalog, clock, protocol.delivery)
    first = support(jobs, t)
    require(sum(first.values()) == answer.value, "covered cases do not support score")
    last = None
    for lo, hi, (tag, i) in answer.minimum:
        require(
            tag in jobs
            and 0 <= i < len(jobs[tag][0])
            and jobs[tag][0][i] == (lo, hi)
            and all(k < lo or k > hi for k in keep)
            and (last is None or lo > last),
            "invalid disjoint lower bound",
        )
        last = hi
    require(
        len(support(jobs, [*keep, *(v[1] for v in answer.minimum)])) == len(jobs),
        "incomplete upper bound",
    )
    if budget is None or budget >= len(keep) + len(answer.minimum):
        require(
            len(first) == len(jobs) and len(t) == len(keep) + len(answer.minimum),
            "incomplete full cover",
        )
    else:
        require(
            not possible(jobs, budget, answer.value + 1, keep), "higher score possible"
        )
        if t:
            require(
                not possible(jobs, len(t) - 1, answer.value, keep),
                "fewer settings possible",
            )
    if answer.value:
        y = answer.tolerance
        require(
            type(y) is int
            and y >= protocol.delivery
            and support(eligible(catalog, clock, y), t) == first,
            "delivery replay",
        )
        wider = eligible(catalog, clock, y + 1)
        next_score = answer.next_value
        require(
            type(next_score) is int
            and next_score < answer.value
            and possible(wider, len(t), next_score, keep)
            and not possible(wider, len(t), next_score + 1, keep),
            "wrong next-femtosecond optimum",
        )
    else:
        require(
            answer.tolerance is None and answer.next_value is None,
            "empty plan with boundary",
        )
    return first
