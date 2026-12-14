"""One exact ridge fit per library on the declared old 96-path set."""

import argparse
import gzip
import json
from fractions import Fraction as F

from benchmark.product.sources import dump, need, sha
from manufacturing.comparison import CORNERS

from . import coverage, derates, device, recovery

PLAN = "6d554ccfa909652403fa369ad7ad3d6fc50627113e0878da15348885b9bb1250"
STORED = coverage.OUTPUT / "coefficients.json"
TARGETS = (
    "area",
    "area1",
    "area2",
    "area3",
    "clock35",
    "base",
    "exchange",
    "mask",
    "maskwide",
)
COLUMNS = ("bias", "upper", "width", "common_fs", "common_n", "rounding")
FEATURE_FILES = ("derates.py", "budget.py", "fit.py")
METHODS = (*derates.METHODS, "adjusted")


def features(row):
    x, y = row["estimates"]["scaled"]
    return (
        F(1),
        F(y, 1000000),
        F(y - x, 100000),
        F(row["sdf_clock_removal_fs"], 100000),
        F(row["common_entries"], 10),
        F(row["rounding_allowance_fs"], 10000),
    )


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def solve(a, b):
    # X'X + diag(0,1,...,1) is positive definite if the sample is nonempty.
    n = len(a)
    points = [[*row, t] for row, t in zip(a, b, strict=True)]
    for i in range(n):
        pivot = points[i][i]
        need(pivot > 0, "invalid normal equation")
        base = points[i] = [v / pivot for v in points[i]]
        for k in range(n):
            if i != k:
                coeff = points[k][i]
                points[k] = [
                    x - coeff * y for x, y in zip(points[k], base, strict=True)
                ]
    weights = [row[-1] for row in points]
    need(
        all(dot(row, weights) == t for row, t in zip(a, b, strict=True)),
        "normal equation mismatch",
    )
    return weights


def fit(rows):
    cols = list(zip(*(features(r) for r in rows), strict=True))
    need(len(cols) == len(COLUMNS) and len(rows) == 96, "fit matrix")
    target = [r["period_fs"] - r["estimates"]["scaled"][1] for r in rows]
    gram = [
        [dot(a, b) + int(j == k and j != 0) for k, b in enumerate(cols)]
        for j, a in enumerate(cols)
    ]
    rhs = [dot(a, target) for a in cols]
    w = solve(gram, rhs)
    return [[f.numerator, f.denominator] for f in w]


def prediction(weights, row):
    prior = {k: row["estimates"][k][1] for k in derates.METHODS}
    beta = [F(n, d) for n, d in weights]
    correction = round(dot(features(row), beta))
    return {**prior, "adjusted": prior["scaled"] + correction}


def run(record=False):
    need(sha((device.BASE / "transfer.md").read_bytes()) == PLAN, "changed transfer")
    raw = gzip.decompress((coverage.OUTPUT / "timing-pilot.json.gz").read_bytes())
    need(sha(raw) == recovery.PINS["pilot"], "different pilot")
    trial = json.loads(raw)["trials"]["two"]
    coeff = {}
    for k in CORNERS:
        rows = [r for r in trial["views"][k]["rows"] if 16 <= r["end"] < 112]
        need([r["end"] for r in rows] == list(range(16, 112)), "different endpoints")
        weights = fit(rows)
        for r in rows:
            need(
                prediction(weights, r)
                == prediction(
                    weights,
                    {
                        m: v
                        for m, v in r.items()
                        if m
                        in (
                            "estimates",
                            "sdf_clock_removal_fs",
                            "common_entries",
                            "rounding_allowance_fs",
                        )
                    },
                ),
                "target leakage",
            )
        coeff[k] = weights
    data = {
        "schema": "sv-product-delay-1",
        "protocol": PLAN,
        "training": sha(raw),
        "netlist": trial["net"],
        "code": {k: sha((device.BASE / k).read_bytes()) for k in FEATURE_FILES},
        "targets": list(TARGETS),
        "training_cases_per_corner": 96,
        "parameters": list(COLUMNS),
        "weights": coeff,
        "evidence": "conditional_on_reported_path",
        "physical": False,
        "approved": False,
    }
    coverage.save(STORED, dump(data), record)
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--issue", action="store_true")
    spec = run(cli.parse_args().issue)
    print("COEFFICIENTS", sha(dump(spec)))
    for k, w in spec["weights"].items():
        print(k, [round(n / d, 3) for n, d in w])
