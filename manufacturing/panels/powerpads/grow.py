"""Optimize the peak edge movement, then the number of modified power pads."""

from collections import Counter
from itertools import combinations
from math import isqrt

from manufacturing.panels.full_setback import inputs
from manufacturing.records import require

from .arrays import AMOUNT, FRAME, GDS, ORIGIN, PLAN, REG, expect, shift

LEVELS = tuple(range(0, 76, 5))
MINIMUM = inputs.TARGET - AMOUNT
RESERVE = 10**6


def area(r):
    return (r[2] - r[0]) * (r[3] - r[1])


def gap2(a, b):
    dx = max(0, b[0] - a[2], a[0] - b[2])
    dy = max(0, b[1] - a[3], a[1] - b[3])
    return dx * dx + dy * dy


def local(wires, fill, locations):
    bounds = {k: shift((-965, -220, 965, 220), *k) for k in locations}
    require(
        all(gap2(a, b) >= 240**2 for a, b in combinations(bounds.values(), 2))
        and all(
            min(l, b, inputs.WIDTH - r, inputs.HEIGHT - t) >= 420
            for l, b, r, t in bounds.values()
        ),
        "coupled pads or outside edge guard",
    )
    counts = Counter(wires)
    for site, box in bounds.items():
        pad = shift(ORIGIN, *site)
        require(counts[pad] == 2, "pad drawing multiplicity")
        obstacles = []
        for group, d in ((wires, 240), (fill, 420)):
            for r in group:
                if d == 240 and r == pad:
                    continue
                if (
                    r[2] <= box[0] - d
                    or r[0] >= box[2] + d
                    or r[3] <= box[1] - d
                    or r[1] >= box[3] + d
                ):
                    continue
                obstacles.append((r, d))
        yield site, pad, obstacles


def capacities(pad, obstacles):
    """For fixed horizontal edges derive independent vertical bounds.

    If a horizontal gap is smaller than d, the integer vertical gap
    must be at least ceil(sqrt(d*d - gap*gap)). The shortfall cap is
    shared across up and down. Extend down first on ties in area.
    """
    l, b, r, t = pad
    best = {k: (0, pad) for k in LEVELS}
    for left in range(0, 46, 5):
        x = l - left
        for right in range(0, 46, 5):
            u = r + right
            up = down = 75
            for (a, y, c, v), dist in obstacles:
                gap = max(0, a - u, x - c)
                if gap >= dist:
                    continue
                required = 1 + isqrt(dist * dist - gap * gap - 1)
                if v <= b:
                    down = min(down, b - v - required)
                elif y >= t:
                    up = min(up, y - t - required)
                else:
                    down = -1
                if min(up, down) < 0:
                    break
            if min(up, down) < 0:
                continue
            down -= down % 5
            up -= up % 5
            for k in LEVELS:
                if k < max(left, right):
                    continue
                yext = min(k, down)
                hext = min(k, up, 100 - yext)
                box = x, b - yext, u, t + hext
                gain = area(box) - area(pad)
                value, old = best[k]
                if gain > value or (gain == value and box < old):
                    best[k] = gain, box
    return best


def schedule(tables):
    totals = [sum(table[k][0] for table in tables.values()) for k in LEVELS]
    require(totals == sorted(totals) and totals[0] == 0, "nonmonotone capacities")
    target = next(
        (v for v in (MINIMUM + RESERVE, MINIMUM) if totals[-1] >= v), totals[-1]
    )
    level = next(k for k, v in zip(LEVELS, totals, strict=True) if v >= target)
    rank = sorted(tables, key=lambda key: (-tables[key][level][0], key))
    moves = []
    earned = 0
    for center in rank:
        if earned >= target:
            break
        gain, coords = tables[center][level]
        require(gain > 0, "missing capacity")
        earned += gain
        moves.append({"at": center, "new": coords, "added_nm2": gain})
    require(
        earned >= target and (not moves or earned - moves[-1]["added_nm2"] < target),
        "unnecessary change",
    )
    return {
        "capacity_nm2": totals,
        "threshold_gain_nm2": MINIMUM,
        "target_gain_nm2": target,
        "peak_nm": level,
        "count": len(moves),
        "edits": moves,
        "gain_nm2": earned,
        "total_nm2": AMOUNT + earned,
        "margin_nm2": earned - MINIMUM,
        "meets_area": earned >= MINIMUM,
        "meets_reserve": earned >= MINIMUM + RESERVE,
    }


def compute(wires, fill, locations):
    require(
        len(locations) == 160 and set(locations) == set(expect()), "power array roster"
    )
    tables = {
        site: capacities(pad, obstacles)
        for site, pad, obstacles in local(wires, fill, locations)
    }
    return {
        "schema": "sv-powerpad-1",
        "decision": "HOLD",
        "approved": False,
        "integrated": False,
        "physical": False,
        "revision": REG,
        "plan": PLAN,
        "original": GDS,
        "start": FRAME,
        "limits_nm": LEVELS,
        "selection": schedule(tables),
        "per_site": [
            {
                "at": k,
                "supply": expect()[k],
                "gains_nm2": [tables[k][d][0] for d in LEVELS],
            }
            for k in sorted(tables)
        ],
    }
