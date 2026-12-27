"""Read the nominations independently and verify every cost and continuous bound."""

import argparse
import csv
import hashlib
import json
from fractions import Fraction as Q
from itertools import pairwise
from pathlib import Path

from ....program import canonical, need
from . import cuts

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
COMPARE = ("scenarios", "margin")
OTHERS = ("reference", "simulation")
LIMIT = 25000
RADII = [0, 1000, 2000, 5000, 10000, LIMIT]
SOURCE = "c7371b72fb9c19c528f8e7bdc3ccb845a0e6dd49"
PLAN = "ab83db4f5d0215b0df823ed0182d884366c91714"
WITNESS = BASE / "tie.json"
ANALYSIS_SOURCES = "55118c028fdd503ddf2023ef3e53e14bf4d284c11fc5e6a25fe5fbc3f49c22c2"


def tables(meta):
    inputs = dict(meta["inputs"])
    need(
        hashlib.sha256(canonical(inputs)).hexdigest() == ANALYSIS_SOURCES,
        "changed source manifest",
    )
    need(
        set(inputs)
        == {
            "records/comparisons.csv",
            "cost/plan.md",
            "records/timing.csv",
            "pairs.csv",
        }
        and meta["plan"] == PLAN
        and meta["source"] == SOURCE
        and meta["cap"] == LIMIT
        and meta["unit"] == "fs"
        and meta["decision"] == "HOLD"
        and meta["physical"] is meta["approved"] is False
        and meta["analysis"] == "retrospective",
        "wrong scope",
    )
    for name, h in inputs.items():
        need(
            hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == h, "unbound input"
        )

    def read(name):
        with (ROOT / name).open(newline="") as stream:
            return list(csv.DictReader(stream))

    y = {}
    maps = {}
    x = {}
    for c in read("records/timing.csv"):
        k = c["task"]
        u = c["job"]
        key = c["map"]
        d = max(int(c["tt_left_fs"]), int(c["tt_right_fs"]))
        need(
            u not in maps and y.setdefault(k, {}).setdefault(key, d) == d,
            "net identity",
        )
        maps[u] = key
        x[u] = int(c["mapped_fs"])
    groups = {k: {s: {} for s in COMPARE + OTHERS} for k in y}
    pair_rows = read("pairs.csv")
    need(len(pair_rows) == 1665 and len(maps) == 370 and len(y) == 37, "volume")
    for row in pair_rows:
        k = row["task"]
        i, j = [k + "-" + row[key] for key in ("first", "second")]
        for s in COMPARE + OTHERS:
            rank = int(row[s])
            if not rank:
                continue
            need(x[i] != x[j] and rank not in groups[k][s], "rank conflict")
            a, b = sorted([i, j], key=x.get)
            groups[k][s][rank] = ((a, b), (maps[a], maps[b]))
    return y, groups


def difference(menu):
    a, b = [dict(menu[s].values()) for s in COMPARE]
    return (
        [a[x] for x in sorted(a.keys() - b.keys())],
        [b[x] for x in sorted(b.keys() - a.keys())],
    )


def audit_money(meta, y, groups):
    for b in range(2, 7):
        for rule in COMPARE + OTHERS:
            row = meta["budget"][str(b)][rule]
            charges = []
            num = 0
            for k, menu in groups.items():
                chosen = set()
                need(set(menu[rule]) == {1, 2, 3}, "ballot")
                for i in (1, 2, 3):
                    (_, _), edge = menu[rule][i]
                    missing = set(edge).difference(chosen)
                    if len(missing) > b - len(chosen):
                        continue
                    chosen.update(missing)
                    u, v = edge
                    charges.append(max(y[k][u] - y[k][v], 0))
                num += len(chosen)
            charges.sort()
            need(
                row
                == {
                    "maps": num,
                    "layouts": 2 * num,
                    "pairs": len(charges),
                    "positive": len(charges) - charges.count(0),
                    "total": sum(charges),
                    "mean": str(Q(sum(charges), len(charges))),
                    "largest": charges[-1],
                    "without_largest": sum(charges[:-1]),
                },
                "budget accounting",
            )
    d = {k: cuts.gap(y[k], *difference(menu)) for k, menu in groups.items()}
    need(
        d == meta["by_task"]
        and meta["omit_family"]
        == {
            str(i): sum(v for k, v in d.items() if not k.startswith("p" + str(i)))
            for i in range(8)
        },
        "contribution mismatch",
    )


def narrow(y, edges):
    keys = sorted({k for side in edges for pair in side for k in pair})
    return {k: y[k] for k in keys}


def unconstrained(v, plus, minus, r):
    return sum(max(v[i] + r - v[j] + r, 0) for i, j in plus) - sum(
        max(v[i] - r - v[j] - r, 0) for i, j in minus
    )


def validate(meta):
    y, groups = tables(meta)
    audit_money(meta, y, groups)
    local = meta["curves"]
    need(set(local) == set(y), "missing local curve")
    probes = 0
    relaxed = {str(r): [0, 0] for r in RADII}
    summary = {}
    for name, sign in (("lower", -1), ("upper", 1)):
        full = cuts.parse(meta[name], LIMIT)
        grid = {r for r, _ in full}
        curves = []
        for k in sorted(y):
            p, n = difference(groups[k])
            a, b = (p, n) if sign == 1 else (n, p)
            v = narrow(y[k], (p, n))
            line = cuts.parse(local[k][name], LIMIT)
            need(
                all(sign * t <= sign * e for (_, t), (_, e) in pairwise(line)),
                "nonmonotonic bound",
            )
            probes += cuts.prove(v, a, b, line, sign)
            grid.update(r for r, _ in line)
            curves.append(line)
            for r in RADII:
                relaxed[str(r)][int(sign == 1)] += sign * unconstrained(v, a, b, r)
        for t in sorted(grid):
            need(
                cuts.at(full, t) == sum(cuts.at(c, t) for c in curves),
                "nonadditive envelope",
            )
        summary[name] = full
    need(set(meta["sample"]) == set(relaxed), "missing budget")
    for r, row in meta["sample"].items():
        interval = [cuts.at(c, Q(r)) for c in summary.values()]
        lo, hi = relaxed[r]
        need(
            lo <= interval[0] <= interval[1] <= hi
            and row["independent"] == [lo, hi]
            and row["shared"] == list(map(str, interval)),
            "sample or relaxation",
        )
    sign = 1 if sum(meta["by_task"].values()) <= 0 else -1
    line = summary["upper" if sign > 0 else "lower"]
    certified = {"status": "unreachable"}
    if meta["tie"] is None:
        need(sign * line[-1][1] < 0, "missed tie")
    else:
        radius = Q(meta["tie"])
        need(
            cuts.at(line, radius) == 0
            and all(sign * v < 0 for r, v in line if r < radius),
            "late or spurious tie",
        )
        offsets = {}
        total = Q(0)
        for k, menu in sorted(groups.items()):
            p, n = difference(menu)
            v = narrow(y[k], (p, n))
            _, z = cuts.solve(v, p if sign > 0 else n, n if sign > 0 else p, radius)
            changes = {name: z[name] - v[name] for name in v if z[name] != v[name]}
            need(all(abs(d) <= radius for d in changes.values()), "witness outside box")
            offsets[k] = {key: str(delta) for key, delta in changes.items()}
            total += cuts.gap(z, p, n)
        need(not total, "failed to exhibit a tie")
        certified = {
            "status": "attained",
            "radius_fs": str(radius),
            "unlisted_shift_fs": 0,
            "by_task": offsets,
        }
    return probes, certified


def replay(record=False):
    report = json.loads((BASE / "report.json").read_bytes())
    n, proof = validate(report)
    if record:
        with WITNESS.open("xb") as file:
            file.write(canonical(proof))
    need(WITNESS.read_bytes() == canonical(proof), "changed witness")
    print(
        "Verified all curves at",
        n,
        "knots with adjacent active branches, tie",
        report["tie"],
        "fs. HOLD",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    replay(**vars(cli.parse_args()))
