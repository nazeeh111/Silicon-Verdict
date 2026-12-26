"""Trace exact policy-difference bounds continuously over the 0 to 50 ps range.

This extension follows the primary evaluation. Every line uses quarter fs
on both axes. A segment stores a joint perturbation attaining its values.
"""

import argparse
import csv
import json
import zlib
from fractions import Fraction
from itertools import combinations, pairwise

from ..program import canonical, need, sha
from . import placement as P
from . import sensitivity as S

LAST = 50 * S.PS
FILE = P.ROOT / "envelopes.json.z"


def cuts(lines, left, right):
    found = {left, right}
    for (m, c), (n, d) in combinations(lines, 2):
        if m == n:
            continue
        x, r = divmod(d - c, m - n)
        need(not r, "unexpected nonintegral knot")
        if left < x < right:
            found.add(x)
    xs = sorted(found)
    return list(pairwise(xs))


def at(row, r):
    return row["base"] + r * row["slope"]


def piece(path, r):
    return next(seg for seg in path if seg["start"] <= r <= seg["stop"])


def trace(profile, mult):
    # Each fixed A witness is the minimum of at most three lines.
    # Sweep their pairwise crossings first. Between successive events
    # only the largest intercept at each slope can win the outer maximum.
    knots = {0, LAST}
    for lines, *_ in profile.rows:
        knots.update(x for x, _ in cuts(lines, 0, LAST))
    ordered = sorted(knots)
    path = []
    for left, right in pairwise(ordered):
        best = {}
        for lines, signs, c, j in profile.rows:
            m, i = min(lines, key=lambda pair: pair[0] * (left + right) + 2 * pair[1])
            v = (i, signs, c, j)
            if m not in best or best[m] < v:
                best[m] = v
        outer = [(m, v[0]) for m, v in best.items()]
        for u, v in cuts(outer, left, right):
            m, i = max(outer, key=lambda pair: pair[0] * (u + v) + 2 * pair[1])
            _, signs, c, j = best[m]
            line = {
                "base": mult * i,
                "slope": mult * m,
                "signs": list(signs),
                "setting": c,
                "competitor": j,
            }
            if path and all(path[-1][key] == value for key, value in line.items()):
                path[-1]["stop"] = v
            else:
                path.append({**line, "start": u, "stop": v})
    need(path[0]["start"] == 0 and path[-1]["stop"] == LAST, "domain")
    for seg in path:
        for x in (seg["start"], seg["stop"]):
            need(
                at(seg, x)
                == mult * profile.endpoint(x)["value_quarter_fs"]
                == mult
                * S.realized(
                    profile.t, profile.ids, profile.a, profile.b, x, seg["signs"]
                ),
                "inactive line or unattained bound",
            )
    return path


def crossing(paths):
    # The sum is affine between the union of task breakpoints. Its root
    # can be a fraction of a quarter-femtosecond even though every knot is integral.
    knots = sorted({0, LAST} | {row["start"] for path in paths for row in path})

    def value(x):
        return sum(at(piece(path, x), x) for path in paths)

    last = 0
    before = value(0)
    need(before > 0, "requires a positive initial sum")
    for stop in knots[1:]:
        current = value(stop)
        need(current <= before, "nonmonotone lower bound")
        if current <= 0:
            point = last + Fraction(before * (stop - last), before - current)
            need(value(point) == 0 and last < point <= stop, "wrong first zero")
            return {
                "radius_ps": str(point / S.PS),
                "bracket": [last, stop],
                "sums": [before, current],
            }
        last, before = stop, current
    return None


def data():
    with (P.ROOT / "tasks.csv").open(newline="") as f:
        tasks = list(csv.DictReader(f))
    with (P.ROOT / "timing.csv").open(newline="") as f:
        times = list(csv.DictReader(f))
    summary = json.loads((P.ROOT / "summary.json").read_bytes())
    need(
        all(r["status"] == "complete" for r in tasks)
        and len(tasks) == 24
        and len(times) == 190,
        "scope",
    )
    for k in ("tasks.csv", "timing.csv", "intervals.csv"):
        need(sha(P.ROOT / k) == summary["uncompressed_sha256"][k], "changed table")
    paths = {}
    contexts = [
        f"{corner}_{side}_fs"
        for corner in ("tt", "ss", "ff")
        for side in ("left", "right")
    ]
    for r in tasks:
        a, b = r["mapped"], r["fitted"]
        if a == b:
            continue
        t = r["task"]
        rows = [q for q in times if q["task"] == t]
        table = {q["job"]: [int(q[name]) for name in contexts] for q in rows}
        for unit in ("source", "mapped"):
            ids = {v["job"]: v["job" if unit == "source" else "map"] for v in rows}
            for key, part in S.PARTITIONS.items():
                profile = S.Bounds(table, a, b, ids, part)
                label = unit + "-" + key
                paths.setdefault(label, {})[t] = {
                    "low": trace(profile.reverse, -1),
                    "high": trace(profile.upper, 1),
                }
    roots = {
        key: crossing([v["low"] for v in group.values()])
        for key, group in paths.items()
    }
    with (P.ROOT / "intervals.csv").open(newline="") as f:
        for rec in csv.DictReader(f):
            group = paths[rec["unit"] + "-" + rec["settings"]]
            x = int(rec["radius_ps"]) * S.PS
            for side in ("low", "high"):
                need(
                    sum(at(piece(b[side], x), x) for b in group.values())
                    == int(rec["sum_" + side + "_quarter_fs"]),
                    "inconsistent endpoint",
                )
    return {
        "schema": "sv-accumulate-envelope-1",
        "summary": sha(P.ROOT / "summary.json"),
        "posthoc": True,
        "physical": False,
        "approved": False,
        "scale": S.PS,
        "through": LAST,
        "paths": paths,
        "first_mean_zero": roots,
    }


def run(record=False):
    doc = data()
    payload = canonical(doc)
    if record:
        with FILE.open("xb") as f:
            f.write(zlib.compress(payload, 9))
    need(zlib.decompress(FILE.read_bytes()) == payload, "stale sensitivity curves")
    for k, v in doc["first_mean_zero"].items():
        print(k, v, float(Fraction(v["radius_ps"])) if v else None)
    print(
        "Segments",
        sum(
            len(z)
            for x in doc["paths"].values()
            for y in x.values()
            for z in y.values()
        ),
        "bytes",
        FILE.stat().st_size,
    )
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    run(cli.parse_args().record)
