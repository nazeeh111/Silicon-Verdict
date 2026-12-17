"""Check the two-stage frontier from recorded channel costs.

First revalidate all 2,040 frozen choices and prove that only one pair
can separate the policies. Then reconstruct its action differences at
interior points and ties and test every root directly in loss space.
This reader does not use the frontier producer, optimizer or gain writer.
"""

import hashlib
import json
from fractions import Fraction as Q
from itertools import pairwise

from . import verify_gain as base

UNIT = 10**12
R = 2 * 10**9
DATA = base.BASE


def require(value, reason):
    if not value:
        raise ValueError("two-stage verification: " + reason)


def prepare():
    raw = (DATA / "reissue.json").read_bytes()
    previous = json.loads(raw)
    require(base.check_gain(previous) == 2040, "scope")
    switches = previous["reissue"]["crossings"]
    plan = json.loads((DATA / "issue.json").read_bytes())
    cost = base.measurements()
    settings = sorted(k[1:] for k in cost if k[0] == 7)
    candidates = [
        t
        for t in settings
        if t[0] in (73, 80, 87) and t[1] in (-193, -98, -5) and t[2] in (5, 98, 193)
    ]
    methods = [
        {k: candidates[k] for k in plan["rules"][name]["set"]}
        for name in ("Decision", "Fit")
    ]
    points = [t for t in settings if t not in candidates]
    nearest = {
        t: tuple(group[base.anchor(t, group)] for group in methods) for t in points
    }

    def cases(factor):
        out = []
        for t, (first, second) in nearest.items():

            def choose7(anchor, z=factor):
                return z * cost[7, *anchor] <= cost[9, *anchor]

            difference = int(choose7(first)) - int(choose7(second))
            if difference:
                out.append((cost[7, *t], cost[9, *t], difference))
        return out

    thresholds = [
        base.relative(-R),
        *(Q(item["factor"]) for item in switches),
        base.relative(R),
    ]
    groups = []
    require(cases(thresholds[0]) == [], "lower endpoint")
    for left, right in pairwise(thresholds):
        middle = cases((left + right) / 2)
        require(middle == cases(right), "tie must be in preceding interval")
        groups.append(middle)
    return hashlib.sha256(raw).hexdigest(), switches, groups


def errors(active, z):
    for x, y, s in active:
        minimum = min(x * z, y)
        # Compare both full regrets against exactly the same target.
        regret7 = (x * z - minimum) / minimum
        regret9 = (y - minimum) / minimum
        yield s * (regret7 - regret9)


def certificate_root(witness, rows, sign):
    ticks = witness["signed_score_gain"]
    a, b = ticks
    require(
        type(a) is type(b) is int and -UNIT < a < b < UNIT and b - a == 1, "root width"
    )
    lo, hi = base.relative(a), base.relative(b)
    require(
        sign * sum(errors(rows, lo)) < 0 < sign * sum(errors(rows, hi)), "root sign"
    )
    above = [(x, y) for x, y, s in rows if x * lo > y]
    below = [(x, y) for x, y, s in rows if x * hi < y]
    require(
        len(above) + len(below) == len(rows) and above and below,
        "target order in bracket",
    )
    lower = max(y / x for x, y in above)
    upper = min(y / x for x, y in below)

    # Independently interpolate the quadratic z * sum of signed costs
    # at the two adjacent target ties and their midpoint.
    def transformed(z):
        return sign * z * sum(errors(rows, z))

    mid = (lower + upper) / 2
    l, m, h = map(transformed, (lower, mid, upper))
    A = ((h - m) / (upper - mid) - (m - l) / (mid - lower)) / (upper - lower)
    B = (m - l) / (mid - lower) - A * (lower + mid)
    C = A * mid * mid + B * mid - m
    require(A > 0 and C > 0 and B.denominator == 1, "polynomial signs")
    return {
        "signed_score_gain": [a, b],
        "score_factor_cell": [str(lower), str(upper)],
        "above_below": [len(above), len(below)],
        "A_B_C": [str(A), int(B), str(C)],
    }


def check(doc, prepared):
    source, boundaries, groups = prepared
    checked = []
    require(len(doc["cells"]) == len(groups) == 4, "interval count")
    for i, (witness, active) in enumerate(zip(doc["cells"], groups, strict=True)):
        sign = active[0][2] if active else 0
        require(all(s == sign for x, y, s in active), "different directions")
        boxes = witness["scores"]
        for box, step in zip(boxes, [-R, 0, R], strict=True):
            values = list(errors(active, base.relative(step)))
            base.verify_enclosure(values, box)
            require(all(type(n) is int for n in box), "signed endpoints")
            require(
                box == [0, 0] if not active else box[1] - box[0] == 1, "score precision"
            )
        checked.append(
            {
                "through_tie": boundaries[i]["index"] if i < 3 else None,
                "count": len(active),
                "sign": sign,
                "scores": boxes,
                "root": certificate_root(witness["root"], active, sign)
                if active
                else None,
            }
        )
    require([c["sign"] for c in checked] == [0, 1, 1, -1], "orientation changes")
    roots = [c["root"]["signed_score_gain"] for c in checked[1:]]
    require(
        max(roots[0][1], roots[1][1]) < -R and 0 < roots[2][0] < roots[2][1] < R,
        "zero set",
    )
    expected = {
        "source": "14a73c44720e9fb1b812d5e472ba77841a88e213",
        "gain_certificate_sha256": source,
        "evidence": "external historical data, post hoc stress test",
        "fabrication_approval": False,
        "project_measurements": 0,
        "scale": UNIT,
        "radius_each_stage": R,
        "cells": checked,
        "decision_strictly_better_in_box": {
            "condition": "both strictly greater",
            "calibration_threshold": boundaries[-1]["signed_gain"],
            "score_threshold": roots[-1],
        },
    }
    require(
        json.dumps(doc, sort_keys=True) == json.dumps(expected, sort_keys=True),
        "record mismatch",
    )
    return expected["decision_strictly_better_in_box"]


if __name__ == "__main__":
    result = check(json.loads((DATA / "frontier.json").read_bytes()), prepare())
    print("Direct regrets and polynomial interpolation confirm", result)
