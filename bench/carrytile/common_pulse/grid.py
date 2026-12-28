"""Exact interval covering on a separated integer grid, with short dual proofs."""

from itertools import pairwise


def windows(row, clock, model):
    """Closed integer request interval. A pass allows equality, a fail does not."""
    if row["ordinal"] not in (-1, 1):
        return None
    fast, slow = sorted(row["threshold_fs"])
    left = (fast + 999) // 1000 + model + clock
    right = (slow - 1) // 1000 - model - clock
    return max(clock + 1, left), right


def solve(intervals, separation, lower=1):
    """Minimize count. An active experiment requires at least two points.

    C(x) counts chosen integers no greater than x. An edge p -> q of
    weight k stands for C(q) >= C(p) + k. Adjacent prefix values cannot
    decrease. Backward edges impose the packing bound on every span.
    The longest path certifies the minimum or exposes a positive cycle.
    """
    if type(separation) is not int or separation <= 0 or type(lower) is not int or lower < 1:
        raise ValueError("invalid request grid")
    spans = sorted(set(intervals))
    if not spans:
        return {"levels_ps": [], "proof": []}
    if any(
        any(type(x) is not int for x in (a, b, k))
        or not lower <= a <= b or k <= 0 for a, b, k in spans
    ):
        raise ValueError("invalid interval or demand")
    last = max(b for _, b, _ in spans) + separation
    cuts = sorted({lower - 1, last} | {t for a, b, _ in spans for t in (a - 1, b)})
    edges = [(a - 1, b, k) for a, b, k in spans] + [(cuts[0], last, 2)]
    edges.extend((a, b, 0) for a, b in pairwise(cuts))
    # In (a,b] at most ceil((b-a)/separation) requests fit.
    for i, b in enumerate(cuts):
        for j in range(i):
            a = cuts[j]
            edges.append((b, a, (a - b) // separation))

    count = {cuts[0]: 0}
    routes = {cuts[0]: []}
    for _ in cuts:
        updated = {}
        for a, b, k in edges:
            if a not in count:
                continue
            proposal = count[a] + k
            if proposal > max(count.get(b, -1), updated.get(b, (-1,))[0]):
                updated[b] = (proposal, [*routes[a], [a, b, k]])
        if not updated:
            break
        for b, (value, path) in updated.items():
            count[b], routes[b] = value, path
    else:
        # A route first improving after |V| edges must revisit a vertex
        # with a strictly larger score. The subpath alone proves conflict.
        path = next(iter(updated.values()))[1]
        seen, total = {}, 0
        for i, (a, b, k) in enumerate(path):
            seen.setdefault(a, (i, total))
            total += k
            if b in seen and seen[b][1] < total:
                return {"levels_ps": None, "proof": path[seen[b][0]:i + 1]}
        raise ArithmeticError("no positive cycle")

    levels = []
    for left, right in pairwise(cuts):
        for _ in range(count[right] - count[left]):
            t = max(left + 1, levels[-1] + separation if levels else lower)
            if t > right:
                raise ArithmeticError("prefix constraints violated")
            levels.append(t)
    return {"levels_ps": levels, "proof": routes[last]}


def make_grid(rows, clock, model, individual, demand):
    step = 2 * clock + 1
    spans, keep = [], []
    count = {"targeted": 0, "reference": 0}
    for i, row in enumerate(rows):
        interval = windows(row, clock, model)
        if interval is None:
            continue
        a, b = interval
        if b - a >= step * (individual - 1):
            spans.append((a, b, demand))
            keep.append(i)
            count[row["arm"]] += 1
    verdict = solve(spans, step, clock + 1)
    pts = verdict["levels_ps"]
    outcome = "incompatible"
    cost = None
    if pts is not None:
        cost = 10 + 6 * 66 * (2 + 2 * len(pts)) if pts else 0
        outcome = "empty" if not pts else ("minimum" if len(pts) <= 126 else "over_budget")
    return {
        "admitted": keep,
        "counts": count,
        "events_per_pretest": cost,
        "outcome": outcome,
        **verdict,
    }
