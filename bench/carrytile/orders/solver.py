"""Exact setpoints in a hypothetical interval model. No instrument interface."""

from collections import Counter, defaultdict
from itertools import product

from manufacturing.records import require

STATIC_FS = 25000


def window(pair, tolerance):
    """Inclusive integer ps. Equality passes at the small threshold only."""
    require(
        len(pair) == 2
        and all(type(p) is int and p > 0 for p in pair)
        and type(tolerance) is int
        and tolerance >= 0,
        "setpoint units",
    )
    fast, slow = sorted(pair)
    radius = STATIC_FS + tolerance
    return (fast + radius + 999) // 1000, (slow - radius - 1) // 1000


def hit(pair, t, g):
    """Direct extreme errors in fs, separate from tick rounding."""
    lo, hi = sorted(pair)
    return t * 1000 - g >= lo + 25000 and t * 1000 + g < hi - 25000


def sweep(boxes, shared):
    """Enumerate event slabs in x and find maximum active weight in y."""
    changes = defaultdict(Counter)
    for ((x, z), (y, u)), n in boxes:
        if shared:
            x, z = max(x, y), min(z, u)
            y, u = 0, 0
        if x > z or y > u:
            continue
        for i, sign in ((x, 1), (z + 1, -1)):
            changes[i][y] += sign * n
            changes[i][u + 1] -= sign * n
    best = 0
    selected = ()
    active = Counter()
    for x in sorted(changes):
        active.update(changes[x])
        mass = 0
        for y in sorted(active):
            mass += active[y]
            require(mass >= 0, "interval balance")
            if mass > best:
                best = mass
                selected = (x, x) if shared else (x, y)
        require(mass == 0, "missing end of interval")
    require(not any(active.values()), "missing x boundary")
    return best, selected


def enumerate_points(cases, tolerance, shared):
    """Independent exhaustive lower-edge search with bitsets and raw periods.

    An optimal hit set can always move to its largest lower limit in
    each coordinate. In shared mode that limit can come from either arm.
    """
    origins = [set(), set()]
    by_weight = defaultdict(int)
    for i, (pair, n) in enumerate(cases):
        for j, periods in enumerate(pair):
            threshold = min(periods) + 25000 + tolerance
            q, r = divmod(threshold, 1000)
            origins[j].add(q + int(bool(r)))
        by_weight[n] |= 1 << i
    if shared:
        both = origins[0] | origins[1]
        origins = [both, both]
    masks = []
    for axis, values in enumerate(origins):
        masks.append(
            {
                t: sum(
                    1 << i
                    for i, (periods, _) in enumerate(cases)
                    if hit(periods[axis], t, tolerance)
                )
                for t in sorted(values)
            }
        )
    points = ((t, t) for t in masks[0]) if shared else product(*masks)
    best = 0
    chosen = ()
    for x, y in points:
        subset = masks[0][x] & masks[1][y]
        if not subset:
            continue
        n = sum(w * (group & subset).bit_count() for w, group in by_weight.items())
        if n > best:
            best, chosen = n, (x, y)
    return best, chosen


def solve(cases, g):
    require(all(type(n) is int and n > 0 for _, n in cases), "invalid weights")
    boxes = [((window(a, g), window(b, g)), n) for (a, b), n in cases]
    eligible = sum(n for rect, n in boxes if all(x <= z for x, z in rect))
    output = {}
    for key, shared in (("common", True), ("separate", False)):
        answer = sweep(boxes, shared)
        require(answer == enumerate_points(cases, g, shared), "setpoint optima differ")
        best, ticks = answer
        winners = [
            i
            for i, (periods, _) in enumerate(cases)
            if ticks
            and all(hit(pair, t, g) for pair, t in zip(periods, ticks, strict=True))
        ]
        require(best == sum(cases[i][1] for i in winners), "selected mass")
        output[key] = (best, ticks, winners[0] if winners else None)
    require(output["common"][0] <= output["separate"][0] <= eligible, "budget nesting")
    return eligible, output
