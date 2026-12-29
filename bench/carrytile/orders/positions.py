"""Explore which bit positions support the fixed clock choices, then refit on subsets."""

import argparse
import json
from collections import Counter
from itertools import product
from pathlib import Path

from asic.carrytile.bypass.design import write
from manufacturing.records import digest, formatted, require

from . import schedule as s
from . import solver

FLOORS = (0, 1, 4, 8)
G = 25_000


def minimum(request):
    return min(j for order in request["orders"] for j in order["targets"])


def chosen(cases, points):
    return [
        i
        for i, (pair, _) in enumerate(cases)
        if points
        and all(solver.hit(p, t, G) for p, t in zip(pair, points, strict=True))
    ]


def inspect(cases, examples, floor):
    keep = [i for i, r in enumerate(examples) if minimum(r) >= floor]
    restricted = [cases[i] for i in keep]
    eligible, results = solver.solve(restricted, G)
    rows = {"individually_eligible": eligible}
    for key, (volume, points, first) in results.items():
        hits = [keep[i] for i in chosen(restricted, points)]
        require(
            sum(cases[i][1] for i in hits) == volume
            and (not hits or hits[0] == keep[first]),
            "selected condition",
        )
        hist = Counter()
        bits = Counter()
        for i in hits:
            r = examples[i]
            hist[(r["c"], r["k"])] += cases[i][1]
            bits[minimum(r)] += cases[i][1]
        rows[key] = {
            "whole_count": volume,
            "requests_ps": list(points),
            "components": len(hits),
            "by_class": {f"{c}/{k}": n for (c, k), n in hist.items()},
            "by_minimum": {str(j): n for j, n in bits.items()},
        }
    return rows


def audit():
    inputs = s.read()
    result = json.loads((s.ROOT / "results.json").read_bytes())
    require(
        result["physical"] is False and result["plan"] == s.PLAN, "baseline identity"
    )
    rows = {}
    for w, t in product(s.WIDTHS, s.CORNERS):
        name = f"{w}/{t}/encode"
        totals, cases, examples = s.count(w, t, "encode", inputs)
        prior = result["panels"][name]
        require(prior["counts"] == totals, "baseline counts")
        rows[name] = {str(floor): inspect(cases, examples, floor) for floor in FLOORS}
        for rule in ("common", "separate"):
            first = rows[name]["0"][rule]
            old = prior["tolerances_fs"][str(G)][rule]
            require(
                (first["whole_count"], first["requests_ps"])
                == (old["count"], old["requests_ps"]),
                "changed primary solution",
            )
            counts = [rows[name][str(f)][rule]["whole_count"] for f in FLOORS]
            require(counts == sorted(counts, reverse=True), "nesting")
        print(
            name,
            "unconditional percentages at 0, 1, 4, 8",
            [r["common"]["whole_count"] * 100 / s.TOTAL for r in rows[name].values()],
            flush=True,
        )
    return {
        "schema": "sv-f-destination-sensitivity-1",
        "results_sha256": digest((s.ROOT / "results.json").read_bytes()),
        "evidence": "model_on_extracted_static_timing",
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "prospective": False,
        "measurements": 0,
        "population": s.TOTAL,
        "tolerance_fs": G,
        "observed": rows,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    body = formatted(audit())
    if args.out:
        write(args.out, {"positions.json": body})
    require(
        ((args.out or s.ROOT) / "positions.json").read_bytes() == body,
        "different positions",
    )
