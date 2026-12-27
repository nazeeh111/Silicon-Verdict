"""Audit the sensitivity report with the earlier sign certificates and direct curves.

This check imports neither the walk solver nor the program that writes the report.
"""

import json
from fractions import Fraction as Q
from itertools import pairwise

from ...fir.certificate import PARTS, Certificate
from ...program import need
from . import cases

RADII = (0, 5, 10, 25)
FRAMES = {
    "cell": "free",
    "side": "side",
    "corner": "corner",
    "source": "shared",
    "map": "free",
}


def check_product(entries, kind, report):
    models = []
    for t, a, b, maps in entries.values():
        ids = maps if kind == "map" else {j: j for j in t}
        clock = PARTS[FRAMES[kind]]
        models.append(
            (Certificate(t, b, a, ids, clock), Certificate(t, a, b, ids, clock))
        )

    def limits(q):
        return [
            -sum((a.upper(q) for a, _ in models), Q()),
            sum((b.upper(q) for _, b in models), Q()),
        ]

    expect = {str(r): [str(v / 4) for v in limits(r * 4000)] for r in RADII}
    need(report["bounds_fs"] == expect, "incorrect product interval")
    effect = Q(expect["0"][0])
    r = Q(report["tie_radius_fs"]) * 4
    left, right = report["bracket_quarter_fs"]
    need(type(left) is type(right) is int, "nonintegral bracket")
    if effect == 0:
        need(r == left == right == 0, "zero contrast must give a tie")
    else:
        need(0 <= left < r <= right == left + 1, "earliest possible tie")
        i = 0 if effect > 0 else 1
        need(
            limits(left)[i] * effect > 0
            and limits(r)[i] == 0
            and limits(right)[i] * effect <= 0,
            "incorrect root",
        )


def switches(item):
    """Find all two-channel changes with twice the difference in fs as argument."""
    t, a, b, _ = item
    jobs = list(t)
    points = {0}
    for j in (a, b):
        i = jobs.index(j)
        # Constant same-channel gap, and gaps against each opposite channel.
        same = max(t[j][c] - t[k][c] for k in jobs[i % 2 :: 2] for c in range(6))
        up = max(
            t[j][c] - t[k][c]
            for k in jobs[1 - i % 2 :: 2]
            for c in range(1 - i % 2, 6, 2)
        )
        down = max(
            t[j][c] - t[k][c] for k in jobs[1 - i % 2 :: 2] for c in range(i % 2, 6, 2)
        )
        points.update((2 * (same - up), 2 * (down - same), down - up))
    return points


def direct(item, bias):
    t, a, b, _ = item
    rows = {
        j: [2 * x + (bias if (i % 2) != (c % 2) else 0) for c, x in enumerate(vals)]
        for i, (j, vals) in enumerate(t.items())
    }
    floor = list(map(min, zip(*rows.values(), strict=True)))

    def loss(k):
        return max(x - y for x, y in zip(rows[k], floor, strict=True))

    return loss(a) - loss(b)


def check_channel(entries, joint, local):
    changes = {k: switches(item) for k, item in entries.items()}
    points = sorted({0}.union(*changes.values()))

    def total(q):
        return sum(direct(item, q) for item in entries.values())

    need(
        len(points) == joint["knots"]
        and total(points[0] - 1) == total(points[0])
        and total(points[-1] + 1) == total(points[-1]),
        "bias partition",
    )
    for r in RADII:
        width = 4000 * r
        lo = hi = 0
        for k, item in entries.items():
            values = [
                direct(item, d) for d in changes[k] | {-width, width} if abs(d) <= width
            ]
            lo += min(values)
            hi += max(values)
        vals = [total(d) for d in set(points) | {-width, width} if abs(d) <= width]
        for key, pair in ((local, [lo, hi]), (joint, [min(vals), max(vals)])):
            need(
                [str(Q(x, 2)) for x in pair] == key["bounds_fs"][str(r)],
                "two-channel interval",
            )
    roots = {Q(d) for d in points if not total(d)}
    for p, q in pairwise(points):
        y, z = total(p), total(q)
        # Confirm linearity on the candidate segments independently at the midpoint.
        need(2 * total(Q(p + q, 2)) == y + z, "undetected kink")
        if y * z < 0:
            roots.add(Q(p * z - q * y, z - y))
    best = min(roots, key=lambda d: (abs(d), d)) if roots else None
    if best is not None:
        need(total(best) == 0, "not a tie")
    need(
        joint["tie_radius_fs"] == (str(abs(best) / 4) if roots else None)
        and joint["first_difference_fs"] == (str(best / 2) if roots else None),
        "common bias radius",
    )


def run():
    report = json.loads((cases.ROOT / "summary.json").read_bytes())
    need(
        report["inputs"] == cases.FILES
        and report["physical"] is report["approved"] is False
        and report["source"] == "7865f2a66a60226e6a6080eeb882904d3d21e207"
        and report["unit"] == "fs"
        and report["schema"] == "sv-polarity-shared-1",
        "study identity",
    )
    data = cases.load()
    need(data.keys() == report["cohorts"].keys(), "cohort list")
    product = channels = 0
    for cohort, rows in data.items():
        need(rows.keys() == report["cohorts"][cohort].keys(), "selector list")
        for method, entries in rows.items():
            record = report["cohorts"][cohort][method]
            need(record["changes"] == sorted(entries), "substituted change")
            fits = record["models"]
            need(
                fits.keys() == set(FRAMES) | {"two_channels", "reset_per_task"},
                "unknown uncertainty assumption",
            )
            for group in FRAMES:
                check_product(entries, group, fits[group])
                product += 1
            check_channel(entries, fits["two_channels"], fits["reset_per_task"])
            channels += 1
    print(
        "Checked",
        product,
        "product models and",
        channels,
        "pairs of two-channel models,",
        4 * (product + 2 * channels),
        "reported intervals. No measured device data.",
    )


if __name__ == "__main__":
    run()
