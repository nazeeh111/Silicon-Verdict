"""Implement the fixed sample-bracket and two-grid decision rule in integer fs."""

from manufacturing.records import require


def contrast(trace, pair):
    direct, neural = map(str, pair)
    table = trace["summary"]["endpoints"]
    a, b = trace["brackets_fs"][direct][-1]
    c, d = trace["brackets_fs"][neural][-1]
    gap = table[direct]["last_delay_fs"] - table[neural]["last_delay_fs"]
    require(a - d <= gap <= b - c, "interpolation outside sampled difference")
    return {
        "gap_fs": gap,
        "bracket_fs": [a - d, b - c],
        "single": all(len(table[k]["directions"]) == 1 for k in (direct, neural)),
    }


def resolve(one, half):
    earlier = one["gap_fs"]
    latest = half["gap_fs"]
    lo, hi = half["bracket_fs"]
    require(lo <= latest <= hi, "invalid fine interval")
    reasons = []
    if not (one["single"] and half["single"]):
        reasons.append("multiple crossings")
    if earlier * latest <= 0:
        reasons.append("different signs or zero")
    if lo <= 0 <= hi:
        reasons.append("overlapping or touching samples")
    radius = 2 * abs(latest - earlier) + 5
    if abs(latest) <= radius:
        reasons.append("grid sensitivity")
    return {
        "sign": 0 if reasons else (1 if latest > 0 else -1),
        "reasons": reasons,
        "change_fs": latest - earlier,
        "radius_fs": radius,
    }


def classify(signs):
    require(
        len(signs) == 3 and all(type(k) is int and k in (-1, 0, 1) for k in signs),
        "need three complete comparisons",
    )
    if -1 in signs and 1 in signs:
        return "sensitive"
    if 0 in signs:
        return "unresolved"
    return "stable"
