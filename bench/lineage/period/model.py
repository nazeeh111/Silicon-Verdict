"""Pure integer interval arithmetic for simultaneous threshold comparisons."""

from pathlib import Path

from manufacturing.records import require

ROOT = Path(__file__).resolve().parent
PLAN = "c1701d4d72e8f733df29658776d49f02e1a8b9321622321e145aed508f7df758"
POLICIES = ("common", "matched", "ignoring", "uniform")
CORNERS = ("ff", "tt", "ss")
LAYOUTS = {"calibration": ("add", "fir35"), "later": ("sub", "fir57")}
RADII = (0, 25, 50)
ARMS = ("conventional", "graph")
ORDERS = ("direct", "alternative")


def gaps(bounds, controls, order):
    """Four intervals at each corner. Direct 1, direct 2, alt 1, alt 2."""
    require(
        order in ORDERS and set(controls) == set(bounds) == set(CORNERS),
        "invalid study",
    )
    scores = []
    for corner in CORNERS:
        limit = controls[corner]
        b = bounds[corner]
        require(
            len(b) == 4
            and type(limit) is int
            and 0 < limit < 20_000_000
            and all(
                type(lo) is type(hi) is int and 0 < lo <= hi < 20_000_000
                for lo, hi in b
            ),
            "missing or out of range estimate",
        )
        fast, slow = (b[:2], b[2:]) if order == "direct" else (b[2:], b[:2])
        control = min(lo for lo, hi in b) - limit
        common = min(lo for lo, hi in slow) - max(hi for lo, hi in fast)
        matched = min(s[0] - f[1] for s, f in zip(slow, fast, strict=True))
        require(common <= matched, "common is stronger than matched")
        scores.append((control, common, matched))
    h, w, p = map(min, zip(*scores, strict=True))
    return {
        "control": h,
        "separation": w,
        "paired": p,
        "common": min(h, w),
        "matched": min(h, p),
        "ignoring": w,
    }


def opening(bounds, controls, order, radius):
    """Quanta are 0.5 fs for centers and widths, 1 fs otherwise."""
    require(radius in RADII, "unsupported sensitivity")
    if gaps(bounds, controls, order)["common"] <= 2000 * radius:
        return None
    result = {}
    for corner, values in bounds.items():
        f, s = (
            (values[:2], values[2:]) if order == "direct" else (values[2:], values[:2])
        )
        start = max(controls[corner], *(x[1] for x in f)) + radius * 1000
        end = min(x[0] for x in s) - radius * 1000
        require(end > start, "empty period interval")
        result[corner] = {
            "lower_fs": start,
            "upper_fs": end,
            "midpoint_twice_fs": start + end,
            "half_width_twice_fs": end - start,
        }
    return result


def record(bounds, controls, order):
    return {
        "order": order,
        "period_fs": bounds,
        "gaps_fs": gaps(bounds, controls, order),
        "intervals": {str(r): opening(bounds, controls, order, r) for r in RADII},
    }


def union_envelope(a, b):
    """Require a single period per corner to serve both reported models."""
    return {
        c: [[min(x[0], y[0]), max(x[1], y[1])] for x, y in zip(a[c], b[c], strict=True)]
        for c in CORNERS
    }


def rank(metric, order, out, bit, word):
    return (metric, -ORDERS.index(order), -out, -bit, -word)


def pick(mask, index):
    """Select the zero-based set bit in increasing numerical word order."""
    require(
        0 <= index < mask.bit_count() and mask.bit_length() <= 65536, "invalid rank"
    )
    low = 0
    for bit in reversed(range(16)):
        split = low + (1 << bit)
        if (mask & ((1 << split) - 1)).bit_count() <= index:
            low = split
    require(mask & (1 << low), "missing assignment")
    return low
