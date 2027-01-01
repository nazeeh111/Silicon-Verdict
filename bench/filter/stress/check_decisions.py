"""Independently check decision bounds by partitioning at every line crossing.

Uses only the standard library. No scheduler, arithmetic or timing parser
from the writer is imported. Run check_graph.py first for the route layer.
"""

import argparse
import itertools
import json
from fractions import Fraction as F
from pathlib import Path

BASE = Path(__file__).resolve().parent
MAIN = (F(4, 5), F(6, 5))
WIDE = (F(1, 2), F(3, 2))
EXTRA = F(201, 10000)
ORDERS = {
    "mask": ["Loop", "Tree", "Packed"],
    "complex": ["Four", "Sums", "Mix"],
    "clamp": ["Extended", "Signs", "Biased"],
}


def check(test, msg):
    if not test:
        raise ValueError(msg)


def no_repeats(values):
    d = dict(values)
    check(len(d) == len(values), "repeated keys")
    return d


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=no_repeats)


def maximum(lines, x):
    return max(a + b * x for a, b in lines)


def flat(row):
    return {tuple(v) for group in row.values() for v in group}


def nodes(lines, band):
    lo, hi = band
    out = {lo, hi}
    for (a, b), (c, d) in itertools.combinations(lines, 2):
        if b != d:
            z = F(a - c, d - b)
            if lo < z < hi:
                out.add(z)
    return sorted(out)


def ratio(a, b, band, r=F(0), only_ends=False):
    upper = {(u, v * (1 + r)) for u, v in a}
    lower = {(u, v * (1 - r)) for u, v in b}
    # On each open cell, each side is affine. Their quotient has
    # derivative of constant sign. All denominator values are positive.
    grid = band if only_ends else nodes(upper | lower, band)
    return max(F(maximum(upper, x), maximum(lower, x)) for x in grid)


def verify_entry(table, record, name, band, r=F(0), ends=False):
    check(record["design"] == name, "wrong option")
    if not all(table[name].values()):
        check(record == {"state": "incomplete", "design": name}, "unknown option")
        return None
    if any(not flat(v) for v in table.values()):
        check(
            record["state"] == "unseen" and not flat(table[record["rival"]]),
            "unseen challenger",
        )
        return None
    check(record["state"] == "bounded", "missing bound")
    top = flat(table[name])
    worst = max(
        ratio(top, flat(v), band, r, ends) for m, v in table.items() if m != name
    )
    check(
        F(record["versus"]) == worst and F(record["excess"]) == max(worst - 1, 0),
        "incorrect supremum",
    )
    other = record["rival"]
    t = F(record["scale"])
    check(
        other != name and band[0] <= t <= band[1] and (not ends or t in band),
        "witness domain",
    )
    for key, side, x in [("upper", name, t * (1 + r)), ("lower", other, t * (1 - r))]:
        item = record[key]
        u, v = item["line"]
        check(item["line"] in table[side][item["job"]], "unknown path")
        check(
            u + v * x == maximum(flat(table[side]), x) == F(item["time_ps"]),
            "witness route",
        )
    check(
        F(record["upper"]["time_ps"]) / F(record["lower"]["time_ps"]) == worst,
        "nonlimiting example",
    )
    return worst


def decisions(table, doc, band, r=F(0), ends=False):
    values = {}
    check([x["design"] for x in doc["rows"]] == list(table), "option coverage")
    for name, rec in zip(table, doc["rows"], strict=True):
        q = verify_entry(table, rec, name, band, r, ends)
        if q is not None:
            values[name] = max(q - 1, 0)
    if not values:
        check(doc["choice"] is None and doc["excess"] is None, "unsupported selection")
        return
    name = min(values, key=values.get)
    check(name == doc["choice"] and values[name] == F(doc["excess"]), "minimax")


def minimum(jobs, name, band, r, tol, record, prior=None):
    one = flat(jobs[name])
    possible = all(jobs[name].values()) and all(
        flat(row) and ratio(one, flat(row), band, r) <= 1 + tol
        for k, row in jobs.items()
        if k != name
    )
    if not possible:
        check(record is None, "invalid certificate")
        return
    check(record is not None and set(record["add"]) == set(jobs), "absent proof")
    cost = 0
    for design, line in jobs.items():
        existing = {s for s in line if prior and prior[design][s]}
        pool = {s for s in line if line[s]} - existing
        ids = record["add"][design]
        check(
            len(ids) == len(set(ids)) and set(ids) <= pool,
            "duplicate or unknown report",
        )
        cost += len(ids)
        if name == design:
            check(set(ids) == pool, "incomplete incumbent")
            continue

        def proves(selected, base=existing, data=line):
            union = {tuple(l) for s in base.union(selected) for l in data[s]}
            return bool(union) and ratio(one, union, band, r) <= 1 + tol

        check(proves(ids), "insufficient rival coverage")
        # Monotonicity permits testing just one fewer record in each row.
        if ids:
            check(
                not any(proves(c) for c in itertools.combinations(pool, len(ids) - 1)),
                "cheaper subset",
            )
    check(type(record["jobs"]) is int and cost == record["jobs"], "wrong cost")


def radius(jobs, name, band, tol, proof):
    upper = flat(jobs[name])

    def supports(r):
        return all(
            ratio(upper, flat(row), band, r) <= 1 + tol
            for k, row in jobs.items()
            if k != name
        )

    if proof is None:
        check(not supports(F(0)), "missed radius")
        return
    r = F(proof["radius"])
    check(0 <= r <= 1 and supports(r), "radius not safe")
    if r < 1:
        edge = proof["boundary"]
        x = F(edge["scale"])
        check(band[0] <= x <= band[1] and edge["rival"] != name, "tightness domain")
        line = tuple(edge["line"])
        lower = flat(jobs[edge["rival"]])
        a, b = line
        v = maximum(lower, x * (1 - r))
        check(
            line in upper and a + b * x * (1 + r) == (1 + tol) * v, "missing equality"
        )
        # The displayed fixed path rises, or all tying rival paths drop,
        # for any sufficiently small increase in the radius at this x.
        check(
            b > 0 or all(d > 0 for c, d in lower if c + d * x * (1 - r) == v),
            "flat equality",
        )


def regimes(menu, band):
    all_lines = set().union(*(flat(row) for row in menu.values()))
    grid = nodes(all_lines, band)
    trace = []
    samples = sorted(grid + [(a + b) / 2 for a, b in itertools.pairwise(grid)])
    for x in samples:
        costs = {k: maximum(flat(row), x) for k, row in menu.items()}
        winners = [k for k, score in costs.items() if score == min(costs.values())]
        if not trace or trace[-1] != winners:
            trace.append(winners)
    return trace


def check_case(task, stage, rec, has_first):
    order = ORDERS.get(task, ["Direct", "Fold", "Delta", "Butterfly"])

    def matrix(mode):
        def get(x):
            if mode == 1:
                return [x["nominal"]]
            return x["segments"] if mode == 0 or x["initial"] else []

        return {k: {s: get(v) for s, v in stage[k].items()} for k in order}

    check(set(order) == set(stage), "design order")
    full = matrix(0)
    simple = matrix(1)
    first = matrix(2) if has_first else None
    expected = {k: int(maximum(flat(row), F(1))) for k, row in full.items()}
    name = min(expected, key=expected.get)
    check(expected == rec["scores_ps"] and name == rec["nominal"], "nominal choice")
    if first is not None:
        check(
            all(first[name].values())
            and all(
                maximum(flat(row), F(1)) >= expected[name] for row in first.values()
            ),
            "timing prefix",
        )
    tests = {"exact": F(0), "allow": EXTRA}
    for level, tol in tests.items():
        radius(full, name, MAIN, tol, rec["radii"][level])
    for mode, band in [("main", MAIN), ("wide", WIDE)]:
        block = rec[mode]
        decisions(simple, block["single"], band)
        decisions(full, block["endpoints"], band, ends=True)
        witnesses = block["winners"]
        check(
            [w["winners"] for w in witnesses] == regimes(full, band),
            "winner progression",
        )
        at = [F(e["scale"]) for e in witnesses]
        check(
            at == sorted(set(at)) and band[0] == at[0] and at[-1] <= band[1],
            "winner points",
        )
        for w, x in zip(witnesses, at, strict=True):
            times = {m: maximum(flat(row), x) for m, row in full.items()}
            check(
                w["winners"]
                == [m for m, v in times.items() if v == min(times.values())],
                "winner at scale",
            )
        misses = [
            ratio({tuple(t) for t in seq}, {tuple(simple[m][s][0])}, band) - 1
            for m, row in full.items()
            for s, seq in row.items()
        ]
        check(
            sum(t > 0 for t in misses) == block["job_path_changes"]
            and max(misses) == F(block["max_single_error"]),
            "one path approximation",
        )
        for local, r in [("shared", F(0)), ("local", F(1, 100))]:
            item = block[local]
            decisions(full, item["all"], band, r)
            if first:
                verify_entry(first, item["first"], name, band, r)
            for level, tol in tests.items():
                section = item[level]
                minimum(full, name, band, r, tol, section["minimum"])
                if first:
                    minimum(first, name, band, r, tol, section["earlier"])
                    minimum(full, name, band, r, tol, section["extra"], first)


def main():
    data = load(BASE / "paths.json")
    result = load(BASE / "decisions.json")
    check(set(result) == set(data) == {"panel", "rtl", "smoothing"}, "cohort list")
    for group, items in data.items():
        check(set(result[group]) == set(items), "task list")
        for task, doc in items.items():
            check_case(task, doc, result[group][task], group != "panel")
        print(
            group,
            len(items),
            "verified tasks including both bands, local radii, minimum records and baselines",
            flush=True,
        )


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()
