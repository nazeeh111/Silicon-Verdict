"""Conservative setup and hold calculations in integer femtoseconds."""

from pathlib import Path

from manufacturing.records import require

from ..period import model as base

ROOT = Path(__file__).resolve().parent
PLAN = "d6333d6806974bd5a1990f2aa39b449161f9cf6ea80271127c4ef3afb0324cd1"
GUARDS = (0, 250)
IMPLICIT = 250000


def aperture(views, floor, hold, order, g):
    """Rows in each timing view end with a list of switching control inputs."""
    require(
        order in base.ORDERS
        and g in GUARDS
        and len(views) in (1, 2)
        and set(floor) == set(hold) == set(base.CORNERS)
        and all(set(v) == set(floor) for v in views),
        "wrong trial",
    )
    span = {}
    score = 10**12
    for c in base.CORNERS:
        setup_limits = []
        stale_limits = []
        require(
            type(floor[c]) is int and floor[c] > 0 and type(hold[c]) is int, "clock"
        )
        for view in views:
            r = view[c]
            require(
                len(r) == 5
                and all(len(pair) == 2 and pair[0] <= pair[1] for pair in r)
                and all(
                    type(n) is int and 0 < n < 20_000_000 for pair in r for n in pair
                ),
                "times",
            )
            new, old = (r[:2], r[2:4]) if order == "direct" else (r[2:4], r[:2])
            setup_limits.extend(b for a, b in new)
            setup_limits.append(r[4][1])
            stale_limits.extend(a for a, b in old)
        lower = max(floor[c], max(setup_limits) + 1000 * g)
        upper = min(stale_limits) - 1000 * g
        score = min(score, upper - lower)
        span[c] = [lower, upper]
    return score, span


def decision(views, floor, hold, order, g):
    width, span = aperture(views, floor, hold, order, g)
    by_radius = {}
    for r in base.RADII:
        shift = r * 1000
        keep = width > 2 * shift and min(hold.values()) > shift
        data = {}
        if keep:
            for c, (low, high) in span.items():
                a, b = low + shift, high - shift
                require(a < b, "empty interval")
                data[c] = {
                    "lower_fs": a,
                    "upper_fs": b,
                    "midpoint_twice_fs": a + b,
                    "half_width_twice_fs": b - a,
                }
        by_radius[str(r)] = {
            "passes": keep,
            "width_fs": width - 2 * shift,
            "open_fs": data,
        }
    return {"width_fs": width, "uncertainty": by_radius}


def record(views, floor, hold, order):
    return {str(g): decision(views, floor, hold, order, g) for g in GUARDS}


def arrivals(periods, checks, bit, clock):
    """Convert [L,U] into [old-value upper clock bound, new-value lower bound].

    Endpoints describe different decisions and do not delimit an arrival range.
    """
    views = {}
    for c in base.CORNERS:
        parts = []
        for (low, high), (s, h) in zip(periods[c], checks[c][str(bit)], strict=True):
            parts.append([low - IMPLICIT - s - max(0, h), high - IMPLICIT])
        parts.append([clock[c], clock[c]])
        views[c] = parts
    return views
