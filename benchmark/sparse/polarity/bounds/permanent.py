"""Exact cross-task effects for a common timing offset per method.

Each row stores the largest unperturbed shortfall of the chosen source
against each competitor over all settings. Biases are shared across rows.
These routines do not fit or alter the policies.
"""

from fractions import Fraction as Q

from ...program import need


def counter(length):
    return (0,) * length


def combine(state, choice, competitor):
    # Add e_choice - e_competitor. The sum of all slopes is zero.
    result = list(state)
    result[choice] += 1
    result[competitor] -= 1
    return tuple(result)


def frontier(rows, radius):
    """Group active competitor lists by net slope, keeping maximal intercept."""
    need(
        (type(radius) is int or type(radius) is Q) and radius >= 0,
        "invalid bias budget",
    )
    need(bool(rows), "empty study")
    m = len(rows[0][1])
    states = {counter(m): (0, ())}
    for chosen, values in rows:
        need(
            len(values) == m
            and 0 <= chosen < m
            and values[chosen] == 0
            and all(type(v) is int for v in values),
            "malformed loss row",
        )
        floor = max(values) - 2 * radius
        fresh = {}
        for j, c in enumerate(values):
            # Within one maximum the chosen-source offset cancels.
            if c < floor:
                continue
            for slope, (base, assignment) in states.items():
                key = combine(slope, chosen, j)
                if key not in fresh or fresh[key][0] < base + c:
                    fresh[key] = (base + c, (*assignment, j))
        states = fresh
    return states


def norm(first, second):
    return sum(abs(a - b) for a, b in zip(first, second, strict=True))


def envelope(rows_a, rows_b, ceiling):
    """At each first slope retain the tightest intercept for each L1 slope.

    Returns a maximum of lower envelopes. Recipes at the upper bound
    identify which competitor must remain active in every second term.
    """
    need(len(rows_a) == len(rows_b) > 0, "different populations")
    pos = frontier(rows_a, ceiling)
    neg = frontier(rows_b, ceiling)
    terms = {}
    for a, (w, _) in pos.items():
        buckets = {}
        for b, (v, walk) in neg.items():
            d = norm(a, b)
            if d not in buckets or w - v < buckets[d][0]:
                buckets[d] = (w - v, b, walk)
        terms[a] = buckets
    return {"terms": terms, "ceiling": ceiling, "sizes": [len(pos), len(neg)]}


def feasible(rows, labels, balance, radius):
    """Find offsets that make all chosen comparisons attain the second loss."""
    zero = Q(-radius)
    offsets = [Q(radius) if x > 0 else zero for x in balance]
    limits = [zero if x < 0 else Q(radius) for x in balance]
    for _ in range(len(offsets) - 1):
        changed = False
        for (_, gaps), active in zip(rows, labels, strict=True):
            for k, w in enumerate(gaps):
                # w_active-z_active >= w_k-z_k
                low = offsets[active] + w - gaps[active]
                if low > offsets[k]:
                    offsets[k] = low
                    changed = True
        if not changed:
            break
    need(
        all(x <= hi for x, hi in zip(offsets, limits, strict=True)), "incompatible box"
    )
    for (_, values), j in zip(rows, labels, strict=True):
        need(
            all(
                values[j] - offsets[j] >= val - offsets[k]
                for k, val in enumerate(values)
            ),
            "inactive comparator",
        )
    return tuple(offsets)


def loss(rows, bias):
    return sum(
        bias[chosen] + max(v - z for v, z in zip(gaps, bias, strict=True))
        for chosen, gaps in rows
    )


def upper(lines, rows_a, rows_b, radius):
    need(
        (type(radius) is int or type(radius) is Q) and 0 <= radius <= lines["ceiling"],
        "outside screened range",
    )
    best = None
    for a, buckets in lines["terms"].items():
        value, b, walk = min(
            (base + d * radius, slope, path)
            for d, (base, slope, path) in buckets.items()
        )
        if best is None or value > best[0]:
            best = value, a, b, walk
    optimum, a, b, path = best
    offsets = feasible(rows_b, path, [x - y for x, y in zip(a, b, strict=True)], radius)
    need(
        loss(rows_a, offsets) - loss(rows_b, offsets) == optimum,
        "nonattaining assignment",
    )
    return Q(optimum), offsets


def crossing(lines):
    """First radius in [0, ceiling] permitting a nonnegative upper value."""
    roots = []
    for bucket in lines["terms"].values():
        if 0 in bucket and bucket[0][0] < 0:
            continue
        level = max([Q(0)] + [Q(-v, m) for m, (v, _, _) in bucket.items() if m > 0])
        if level <= lines["ceiling"]:
            roots.append(level)
    return min(roots, default=None)
