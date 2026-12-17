"""Post hoc exact breakpoints for recalibration on external DaRUS devices.

Use only the published four-reading sets and targets. Preserve the actual split,
issued choices and answers. Never import the production scorer into this check.
"""

import csv
import json
from collections import Counter
from fractions import Fraction as Q
from functools import lru_cache
from hashlib import sha256
from itertools import combinations, pairwise, product
from pathlib import Path

HERE = Path(__file__).resolve().parent
DIR = HERE / "records"
SHA = {
    "choices.csv": "c1c2d00ea53529728dc5f5b6e2bd7a6e4f5796739e9a3f302763133e06fdfcb8",
    "fit.csv": "979b96e1a0bddda9c88bccf0eb4df13dc96c1e5f9b0630c238150176cea0e642",
    "assessment.csv": "3269795fca59fa89bbce59ecf4459557d058b5cd8de87aa199f0156663676fee",
    "results.json": "16532e16cf044a421a2860de8899bf55b5e1aa7073bc2612bc387d0f84f59e42",
}
GRID = tuple(product((73, 80, 87), (-193, -98, -5), (5, 98, 193)))
PAIR = (7, 9)
LIMIT = Q(1, 500)
PRECISION = 10**12
REGIMES = ("Decision", "Fit")


def check(q, reason):
    if not q:
        raise ValueError(reason)


def input_bytes(name):
    data = (DIR / name).read_bytes()
    check(sha256(data).hexdigest() == SHA[name], "changed " + name)
    return data


def rows(name):
    return csv.DictReader(input_bytes(name).decode("ascii").splitlines())


def pos(row):
    return tuple(int(row[k]) for k in ("vdd", "vbbn", "vbbp"))


def multiplier(e):
    """Positive e penalizes unit 07's recorded score relative to unit 09."""
    return ((1 + e) / (1 - e)) ** 3


def bracket(root):
    """Outward enclosure of e where multiplier(e) equals a specified ratio."""
    lo = -PRECISION + 1
    hi = PRECISION - 1
    check(
        multiplier(Q(lo, PRECISION)) < root < multiplier(Q(hi, PRECISION)),
        "unreachable ratio",
    )
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if multiplier(Q(mid, PRECISION)) <= root:
            lo = mid
        else:
            hi = mid
    return [lo, hi]


def bound(z):
    return [z * PRECISION // 1, -(-z * PRECISION // 1)]


def g(z):
    return (z - 1) / min(z, 1)


@lru_cache(maxsize=1)
def data():
    published = json.loads(input_bytes("results.json"))
    check(published["paired"] == 2040 and not published["project_hardware"], "cohort")
    issued = json.loads((DIR / "issue.json").read_bytes())
    check(
        sha256((DIR / "issue.json").read_bytes()).hexdigest()
        == published["issue_sha256"],
        "policy",
    )
    selected = [issued["rules"][m]["set"] for m in REGIMES]
    points = sorted(set().union(*selected))
    raw = {}
    for source in ("fit.csv", "assessment.csv"):
        for r in rows(source):
            i = int(r["dut"])
            if i < 6:
                continue
            k = i, pos(r)
            check(k not in raw and r["status"] == "ok", "measurement")
            raw[k] = abs(Q(r["vdd_current"])) / Q(r["frequency"]) ** 2
    check(len(raw) == 1155, "five devices, 231 readings each")
    levels = {
        ij: {k: raw[ij[1], GRID[k]] / raw[ij[0], GRID[k]] for k in points}
        for ij in combinations(range(6, 11), 2)
    }
    targets = {}
    rules_seen = set()
    for r in rows("choices.csv"):
        i, j = int(r["left"]), int(r["right"])
        t = pos(r)

        def dist(k, t=t):
            return sum(
                ((x - y) * s) ** 2
                for x, y, s in zip(t, GRID[k], (199, 16, 16), strict=True)
            ), k

        a, b = (min(option, key=dist) for option in selected)
        for m, q in zip(REGIMES, (a, b), strict=True):
            check(
                r[m] == ("L" if levels[i, j][q] > 1 else "R") and levels[i, j][q] != 1,
                "nominal decision",
            )
        labels = {
            r[m] for m in (*REGIMES, "Center", "Speed", "Interpolate", "Distance")
        }
        check(labels <= {"L", "R"}, "unexpected tie")
        if len(labels) > 1:
            rules_seen.add((t, i, j))
        if (i, j) == PAIR:
            targets[t] = a, b, raw[i, t] / raw[j, t], r["Speed"] == "L"
    check(
        len(rules_seen) == 173 and {(i, j) for _, i, j in rules_seen} == {PAIR},
        "six-rule overlap",
    )
    check(len(targets) == 204, "missing switched pair")
    return levels, targets


def terms(z, retune=True, reference="Decision", right_limit=False):
    limits, targets = data()
    gates = limits[PAIR]

    def left(k):
        return gates[k] > z if right_limit else gates[k] >= z

    check(
        reference == "Decision" or (reference == "Speed" and not retune),
        "unavailable policy",
    )
    diffs = {}
    counts = [0, 0]
    for t, (a, b, r, fast) in targets.items():
        x = (left(a) if retune else gates[a] > 1) if reference == "Decision" else fast
        y = left(b) if retune else gates[b] > 1
        counts[0] += x != ((gates[a] > 1) if reference == "Decision" else fast)
        counts[1] += y != (gates[b] > 1)
        if x != y:
            diffs[t] = (int(x) - int(y), r)
    return diffs, counts


def contrast(diffs, z):
    return sum((sign * g(r * z) for sign, r in diffs.values()), start=Q(0)) / 2040


def row(z, retune=True):
    # For the illustrative paired perturbation the other three gains equal 1.
    diffs, edits = terms(z, retune)
    return {
        "disagreements": len(diffs),
        "changed_choices": edits,
        "mean_delta": bound(contrast(diffs, z)),
    }


def certificate():
    levels, targets = data()
    low, high = multiplier(-LIMIT), multiplier(LIMIT)
    # A pair's score ratio always belongs to [low,high], even if all gains
    # differ. A changed choice elsewhere would invalidate the reduction.
    for ij, v in levels.items():
        if ij == PAIR:
            continue
        check(all(q < low or q > high for q in v.values()), "another anchor can switch")
    other = min(
        (max(q, 1 / q), ij, k, q)
        for ij, gates in levels.items()
        if ij != PAIR
        for k, q in gates.items()
    )
    inside = sorted((v, k) for k, v in levels[PAIR].items() if low < v < high)
    check([k for _, k in inside] == [24, 12, 22], "breakpoint order")
    cuts = [low, *(v for v, _ in inside), high]
    segments = []
    for a, b in pairwise(cuts):
        active, _ = terms(b)
        check(active == terms(a, right_limit=True)[0], "open-cell assignments")
        signs = {sign for sign, _ in active.values()}
        check(len(signs) <= 1, "need another monotonicity proof")
        left = contrast(active, a)
        right = contrast(active, b)
        if not signs:
            check(left == right == 0, "nonzero empty difference")
        elif signs == {1}:
            check(0 < left < right, "not positive throughout")
        else:
            check(right < left < 0, "not negative throughout")
        segments.append(
            {
                "active": len(active),
                "direction": next(iter(signs), 0),
                "left_limit": bound(left),
                "right_included": bound(right),
            }
        )
    check([r["active"] for r in segments] == [0, 14, 16, 35], "switch count")
    check(
        terms(low)[0] == {}
        and low < inside[0][0] < 1 < inside[1][0] < inside[2][0] < high,
        "domain",
    )
    check(inside[2][0] < 1 / inside[0][0], "other side is nearer")
    # Fix predictions at their measured calibration. Under this alternative
    # model the Speed comparison has a much smaller sign-change radius.
    speed, _ = terms(Q(1), False, "Speed")
    check(
        len(speed) == 159 and all(s == -1 for s, _ in speed.values()),
        "speed orientation",
    )
    selected = {t: -g(r) for t, (_, r) in speed.items()}
    ordered = sorted(selected, key=selected.get)
    total = sum(selected.values())
    one = total - selected[ordered[0]]
    two = one - selected[ordered[1]]
    check(one < 0 < two, "minimum selective omissions")

    def fixed(step):
        return contrast(speed, multiplier(Q(-step, PRECISION)))

    lo, hi = 0, 10**9
    check(fixed(lo) < 0 < fixed(hi), "fixed speed endpoints")
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if fixed(mid) < 0:
            lo = mid
        else:
            hi = mid
    check(fixed(lo) < 0 <= fixed(hi), "wrong minimum")
    at_1 = multiplier(Q(1, 1000))
    return {
        "post_hoc": True,
        "external_only": True,
        "physical_sv": False,
        "approves_fabrication": False,
        "input_sha256": SHA,
        "scale": "outward integer intervals, gain and relative regret in units of 1e-12",
        "all_rules": {"nonunanimous": 173, "pair": [7, 9], "attempts": 2040},
        "reissue": {
            "radius_checked": "1/500",
            "nearest_other_pair": {
                "pair": other[1],
                "anchor": other[2],
                "signed_gain": bracket(other[3]),
            },
            "crossings": [
                {"index": k, "factor": str(q), "signed_gain": bracket(q)}
                for q, k in inside
            ],
            "cells": segments,
            "anchor_counts": [
                [a, b, n]
                for (a, b), n in sorted(
                    Counter(z[:2] for z in targets.values()).items()
                )
            ],
            "last_guaranteed_index": 22,
            "plus_0.1_percent": row(at_1),
            "minus_0.17_percent": row(multiplier(Q(-17, 10000))),
            "plus_0.1_percent_fixed": row(at_1, False),
        },
        "speed_minus_fit_fixed": {
            "switched": len(speed),
            "adverse_gain": [lo, hi],
            "at_0.05_percent": bound(fixed(500000000)),
            "two_deletions": ordered[:2],
            "after_one": bound(one / 2030),
            "after_two": bound(two / 2020),
        },
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    options = parser.parse_args()
    result = certificate()
    raw = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    dest = DIR / "reissue.json"
    if options.save:
        with dest.open("xb") as f:
            f.write(raw)
    check(raw == dest.read_bytes(), "changed sensitivity")
    print(
        "Verified common device gains and exact switches",
        result["reissue"]["crossings"],
    )
    print("Historical data only. No fabrication or hardware decision.")
