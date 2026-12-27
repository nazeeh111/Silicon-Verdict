"""Sharp total savings and exact first ties for several error-sharing assumptions."""

import argparse
import json
from fractions import Fraction as Q
from functools import lru_cache
from itertools import combinations, pairwise

from benchmark.product.sources import put

from ...program import canonical, need, sha
from . import cases, check, model

BUDGETS = (0, 5, 10, 25)
FRAMES = {
    "cell": (0, 1, 2, 3, 4, 5),
    "side": (0, 1, 0, 1, 0, 1),
    "corner": (0, 0, 1, 1, 2, 2),
    "source": (0, 0, 0, 0, 0, 0),
    "map": (0, 1, 2, 3, 4, 5),
}
FILE = cases.ROOT / "summary.json"


def identify(item, group):
    t, _, _, maps = item
    if group == "alternating":
        return {j: [(i + c) % 2 for c in range(6)] for i, j in enumerate(t)}
    return {
        j: [(maps[j] if group == "map" else j, h) for h in FRAMES[group]] for j in t
    }


def solve(item, ids, radius, reverse=False):
    t, a, b, _ = item
    if reverse:
        a, b = b, a
    box = model.centered(ids, radius)
    report = model.upper(t, ids, a, b, box)
    return check.verify(t, ids, a, b, box, report)


def product_effect(items, group):
    # Integer periods. All intersections for these product groupings have
    # slopes in {0,2,4}, hence lie on the quarter-femtosecond grid.
    prepared = [(t, identify(t, group)) for t in items.values()]

    @lru_cache(None)
    def total(q, reverse):
        return sum((solve(item, ids, Q(q, 4), reverse) for item, ids in prepared), Q())

    intervals = {
        str(r): [str(-total(4000 * r, True)), str(total(4000 * r, False))]
        for r in BUDGETS
    }
    gain = total(0, False)
    if not gain:
        return {
            "bounds_fs": intervals,
            "tie_radius_fs": "0",
            "bracket_quarter_fs": [0, 0],
        }

    def erased(q):
        return total(q, gain > 0)

    left, right = (
        0,
        4
        * max(
            max(v) - min(v)
            for item, _ in prepared
            for v in zip(*item[0].values(), strict=True)
        )
        + 4,
    )
    need(erased(left) < 0 <= erased(right), "unbracketed tie")
    while left + 1 < right:
        mid = (left + right) // 2
        if erased(mid) >= 0:
            right = mid
        else:
            left = mid
    exact = left - Q(erased(left), erased(right) - erased(left))
    need(erased(exact) == 0 and left < exact <= right, "exact aggregate tie")
    return {
        "bounds_fs": intervals,
        "tie_radius_fs": str(exact / 4),
        "bracket_quarter_fs": [left, right],
    }


def pieces(item, ids, name):
    t = item[0]
    lines = {}
    for j, row in t.items():
        for x, y, hi, lo in zip(t[name], row, ids[name], ids[j], strict=True):
            slope = hi - lo
            lines[slope] = max(lines.get(slope, x - y), x - y)
    return lines


def change_knots(lines):
    return {Q(b - a, i - j) for (i, a), (j, b) in combinations(lines.items(), 2)}


def curve(item):
    labels = identify(item, "alternating")
    return tuple(pieces(item, labels, name) for name in item[1:3])


def eval_curve(line, x):
    return max((constant + slope * x for slope, constant in line.items()))


def aggregate(curves, x):
    return sum((eval_curve(pos, x) - eval_curve(neg, x) for pos, neg in curves), Q())


def across_tasks(items):
    # One permanent bias per channel. Their difference d lies in [-2r,2r].
    # Every loss is a maximum of at most three lines in d.
    functions = [curve(t) for t in items.values()]
    knots = sorted({Q(0)}.union(*(change_knots(f) for pair in functions for f in pair)))
    values = {x: aggregate(functions, x) for x in knots}
    # Every source is read on both channels and has opposite-channel
    # competitors on both pins. The aggregate is constant beyond all knots.
    need(
        all(set(f) == {-1, 0, 1} for pair in functions for f in pair),
        "channel coverage",
    )
    roots = [x for x, v in values.items() if not v]
    for x, y in pairwise(knots):
        if values[x] * values[y] < 0:
            roots.append(x - values[x] * (y - x) / (values[y] - values[x]))
    near = min(roots, key=lambda v: (abs(v), v)) if roots else None
    if near is not None:
        need(aggregate(functions, near) == 0, "channel tie")
    out = {}
    for r in BUDGETS:
        width = Q(2000 * r)
        candidates = [v for x, v in values.items() if abs(x) <= width]
        candidates.extend(aggregate(functions, x) for x in (-width, width))
        out[str(r)] = [str(min(candidates)), str(max(candidates))]
    return {
        "bounds_fs": out,
        "tie_radius_fs": None if near is None else str(abs(near) / 2),
        "first_difference_fs": None if near is None else str(near),
        "knots": len(knots),
    }


def local_channels(items, shared):
    bounds = {}
    for r in BUDGETS:
        low = high = Q(0)
        for item in items.values():
            ids = identify(item, "alternating")
            low -= solve(item, ids, r * 1000, True)
            high += solve(item, ids, r * 1000)
        x, y = map(Q, shared["bounds_fs"][str(r)])
        need(low <= x <= y <= high, "global bias must be a restriction")
        bounds[str(r)] = [str(low), str(high)]
    return {"bounds_fs": bounds}


def analyze():
    splits = cases.load()
    pilot = json.loads((cases.FIRST / "records/summary.json").read_bytes())[
        "reduction_quarter_fs"
    ]
    extension = json.loads((cases.SECOND / "records/summary.json").read_bytes())[
        "remaining_sum_bounds"
    ]
    entries = {}
    for cohort, choices in splits.items():
        out = {}
        for name, items in choices.items():
            row = {g: product_effect(items, g) for g in FRAMES}
            joint = across_tasks(items)
            row["two_channels"] = joint
            row["reset_per_task"] = local_channels(items, joint)
            for r in map(str, BUDGETS):
                reference = (
                    [sum(s[name][r][i] for s in (pilot, extension)) for i in (0, 1)]
                    if cohort == "combined"
                    else (pilot if cohort == "initial" else extension)[name][r]
                )
                need(
                    [4 * Q(z) for z in row["cell"]["bounds_fs"][r]] == reference,
                    "prior comparison",
                )
                low, high = map(Q, row["cell"]["bounds_fs"][r])
                for spec in row.values():
                    x, y = map(Q, spec["bounds_fs"][r])
                    need(low <= x <= y <= high, "inconsistent box")
            out[name] = {"changes": sorted(items), "models": row}
            print(
                cohort,
                name,
                len(items),
                {
                    m: o.get("tie_radius_fs")
                    for m, o in row.items()
                    if m != "reset_per_task"
                },
                flush=True,
            )
        entries[cohort] = out
    return {
        "schema": "sv-polarity-shared-1",
        "source": "7865f2a66a60226e6a6080eeb882904d3d21e207",
        "inputs": cases.FILES,
        "approved": False,
        "physical": False,
        "unit": "fs",
        "cohorts": entries,
    }


def verify(record=False):
    summary = analyze()
    blob = canonical(summary)
    if record and not FILE.exists():
        put(FILE, blob)
    need(FILE.read_bytes() == blob, "sensitivity record")
    print(sha(blob), "verified bounds and first ties. No hardware observations.")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    verify(parser.parse_args().record)
