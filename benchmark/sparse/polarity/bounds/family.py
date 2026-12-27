"""Certified post-hoc sensitivity to permanent offsets shared by method name."""

import argparse
import json
from fractions import Fraction as Q

from benchmark.product.sources import put

from ...program import canonical, need, sha
from . import cases, permanent

CAP = 25000
BUDGETS = (0, 5000, 10000, 25000)
REPORT = cases.ROOT / "permanent.json"


def prepare(blocks):
    labels = None
    sides = ([], [])
    for t, a, b, _ in blocks.values():
        names = tuple(j.split("-", 1)[1] for j in t)
        if labels is None:
            labels = names
        need(names == labels and len(names) == len(set(names)) == 10, "missing method")
        for store, source in zip(sides, (a, b), strict=True):
            chosen = names.index(source.split("-", 1)[1])
            worst = tuple(
                max(x - y for x, y in zip(t[source], row, strict=True))
                for row in t.values()
            )
            store.append((chosen, worst))
    return labels, sides


def exact(blocks):
    if not blocks:
        return {
            "changes": [],
            "constant_zero": True,
            "tie_radius_fs": "0",
            "bounds_fs": {str(r): ["0", "0"] for r in BUDGETS},
        }
    names, (a, b) = prepare(blocks)
    maximum = permanent.envelope(a, b, CAP)
    minimum = permanent.envelope(b, a, CAP)
    limits = {}
    witnesses = {}
    for v in BUDGETS:
        hi, y = permanent.upper(maximum, a, b, v)
        low, x = permanent.upper(minimum, b, a, v)
        need(-low <= hi, "range sign")
        limits[str(v)] = [str(-low), str(hi)]
        witnesses[str(v)] = [list(map(str, x)), list(map(str, y))]
    gain = Q(limits["0"][0])
    forward = gain <= 0
    terms, first, second = (maximum, a, b) if forward else (minimum, b, a)
    root = permanent.crossing(terms)
    witness = None
    if root is not None:
        z, values = permanent.upper(terms, first, second, root)
        need(z == 0, "tie point")
        witness = list(map(str, values))
    return {
        "changes": list(blocks),
        "methods": list(names),
        "constant_zero": False,
        "bounds_fs": limits,
        "extremal_offsets_fs": witnesses,
        "tie_radius_fs": None if root is None else str(root),
        "tie_offsets_fs": witness,
        "states": maximum["sizes"],
    }


def study():
    old = json.loads((cases.ROOT / "summary.json").read_bytes())
    results = {}
    for group, rows in cases.load().items():
        results[group] = {}
        for name, blocks in rows.items():
            measured = exact(blocks)
            results[group][name] = measured
            local = old["cohorts"][group][name]["models"]["source"]["bounds_fs"]
            for r in BUDGETS:
                left, right = map(Q, local[str(r // 1000)])
                lo, hi = map(Q, measured["bounds_fs"][str(r)])
                need(left <= lo <= hi <= right, "a common offset is a restriction")
            print(
                group,
                name,
                measured["bounds_fs"]["10000"],
                measured["tie_radius_fs"],
                measured.get("states"),
                flush=True,
            )
    return {
        "schema": "sv-method-offsets-1",
        "physical": False,
        "approved": False,
        "primary": "post_hoc",
        "per_task_reference": "a38bce0780d22762375030ab83f11efed9f1fe78",
        "unit": "fs",
        "cap": CAP,
        "inputs": cases.FILES,
        "cohorts": results,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    options = cli.parse_args()
    raw = canonical(study())
    if options.record and not REPORT.exists():
        put(REPORT, raw)
    need(REPORT.read_bytes() == raw, "changed report")
    print(sha(raw), "checked permanent offsets, no chip data")
