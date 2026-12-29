"""Reproduce a clock window using the exact matched endpoint population."""

import argparse
from collections import Counter
from fractions import Fraction as Q
from itertools import pairwise, product
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ..bypass.design import write
from . import forecast as f
from . import records, score

FILE = "windows.json"
TOLERANCES = (0, 25_000, 95_750, 250_000)
FULL = 1 << 65


def bounds(arm, tolerance):
    require(type(tolerance) is int and tolerance >= 0, "delivery allowance")
    return (
        -(-(max(arm.fast, arm.control, *arm.peaks) + 25_000 + tolerance) // 1000),
        (arm.slow - 25_001 - tolerance) // 1000,
    )


def ranges(group, limit):
    spans = []
    for test in group:
        ranges = [bounds(a, limit) for a in test.pair]
        if all(a <= b for a, b in ranges):
            spans.append((ranges, test))
    return spans


def gap(left, right):
    return max(0, left[0] - right[1], right[0] - left[1])


def by_window(group, tolerance):
    """Jointly sweep cells of constant membership using only closed integer bounds."""
    terms = ranges(group, tolerance)
    thresholds = [
        sorted(
            {t for interval, _ in terms for t in (interval[i][0], interval[i][1] + 1)}
        )
        for i in range(2)
    ]
    classes = Counter()
    evidence = []
    # For each slab use the nearest pair of integers in its two coordinates.
    for x, endx in pairwise(thresholds[0]):
        selected = [(axes[1], u) for axes, u in terms if axes[0][0] <= x <= axes[0][1]]
        if not selected:
            continue
        for y, endy in pairwise(thresholds[1]):
            members = [u for interval, u in selected if interval[0] <= y <= interval[1]]
            if not members:
                continue
            dx, dy = (x, endx - 1), (y, endy - 1)
            minimum = gap(dx, dy)
            a, b = max(x, min(y, dx[1])), max(y, min(x, dy[1]))
            require(
                abs(a - b) == minimum and dx[0] <= a <= dx[1] and dy[0] <= b <= dy[1],
                "bad separation",
            )
            mass = sum(v.mass for v in members)
            evidence.append((minimum, -mass, a, b))
    frontier = []
    best = 0
    for extra, neg, tx, ty in sorted(evidence):
        if -neg <= best:
            continue
        best = -neg
        direct = 0
        classes.clear()
        for u in group:
            if all(
                1000 * t - tolerance >= max(arm.control, arm.fast, *arm.peaks) + 25000
                and 1000 * t + tolerance < arm.slow - 25000
                for arm, t in zip(u.pair, (tx, ty), strict=True)
            ):
                direct += u.mass
                classes[f"{u.case['c']}/{u.case['k']}"] += u.mass
        require(best == direct, "witness mass")
        frontier.append(
            {
                "separation_ps": extra,
                "mass": best,
                "fraction": str(Q(best, FULL)),
                "example_ps": [tx, ty],
                "classes": dict(classes),
            }
        )
    return frontier


def endpoints(group, choice):
    points = choice["requests_ps"]
    members = [
        test
        for test in group
        if points
        and all(
            lo <= tick <= hi
            for (lo, hi), tick in zip(
                [bounds(a, 25000) for a in test.pair], points, strict=True
            )
        )
    ]
    require(sum(u.mass for u in members) == choice["mass"], "membership")
    if not members:
        return None
    windows = [
        (
            max(bounds(u.pair[i], 25000)[0] for u in members),
            min(bounds(u.pair[i], 25000)[1] for u in members),
        )
        for i in range(2)
    ]
    return {
        "ranges_ps": windows,
        "distance_ps": gap(*windows),
        "components": len(members),
        "example": members[0].case,
        "restrictions": [
            {
                "fast_fs": b.fast,
                "slow_fs": b.slow,
                "control_fs": b.control,
                "bypass_peak_fs": max(b.peaks),
                "early_fs": max(b.control, b.fast, *b.peaks),
            }
            for b in members[0].pair
        ],
    }


def study(values, baseline):
    report = {}
    for depth, t in product(f.DEPTHS, f.CORNERS):
        panel = [values[order + f"-b{depth}", t] for order in f.ORDERS]
        group, _, _ = score.population(panel, t)
        key = f"{depth}/{t}"
        original = baseline["clocks"][key]["floors"]["0"]
        curves = {str(g): by_window(group, g) for g in TOLERANCES}
        primary = curves["25000"]
        shared = (
            primary[0]["mass"] if primary and primary[0]["separation_ps"] == 0 else 0
        )
        separate = primary[-1]["mass"] if primary else 0
        require(
            shared == original["common"]["word"]["mass"]
            and separate == original["separate"]["word"]["mass"],
            "opposing optimizer",
        )
        report[key] = {
            "curves": curves,
            "first": {
                arm: endpoints(group, original[arm]["word"]) for arm in score.ARMS
            },
        }
        print(key, [(p["separation_ps"], p["fraction"]) for p in primary])
    return {
        "schema": "sv-direct-clock-distance-1",
        "evidence": "model_on_extracted_static_timing",
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "measurements": 0,
        "prospective": False,
        "parent": digest(formatted(baseline)),
        "panels": report,
    }


if __name__ == "__main__":
    import json

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    raw = formatted(
        study(records.read(), json.loads((records.HERE / score.RESULT).read_bytes()))
    )
    if args.out:
        write(args.out, {FILE: raw})
    require(raw == ((args.out or records.HERE) / FILE).read_bytes(), "distance result")
