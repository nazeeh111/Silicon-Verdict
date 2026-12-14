"""Freeze both decision points. Never load the right-side evaluation here."""

import argparse
import csv
import hashlib
import itertools
import sys
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from fractions import Fraction
from pathlib import Path

# The historical SV4 toolchain also has a binding.py and alters sys.path.
# Resolve our local module identically for the standalone and engine imports.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import binding
import programs as p
from programs import DATA, METHODS, encoded, hashfile, require

D = Decimal
FIRST = ("ticks", "depth", "fpga", "ideal")
LABELS = (
    "ideal_over_left",
    "left_tt",
    "fpga",
    "ticks",
    "depth",
    "gates",
    "lut",
    "adders",
)
VIEWS = ("tt", "ff", "ss")


def solve(matrix, target):
    """Gauss-Jordan elimination on a positive definite normal system."""
    n = len(target)
    rows = [[*a, b] for a, b in zip(matrix, target, strict=True)]
    for i in range(n):
        diag = rows[i][i]
        require(diag > 0, "singular training system")
        rows[i] = [t / diag for t in rows[i]]
        for j in range(n):
            if j != i:
                scale = rows[j][i]
                rows[j] = [a - scale * b for a, b in zip(rows[j], rows[i], strict=True)]
    return [r[-1] for r in rows]


def features(row):
    return [
        (D(row["ideal"]) / D(row["left_tt"])).ln(),
        *(D(row[k]).ln() for k in LABELS[1:]),
    ]


def average(x):
    return sum(x) / D(len(x))


def step(z, mu, sigma):
    return [(x - m) / s for x, m, s in zip(z, mu, sigma, strict=True)]


def fit():
    with p.TRAINING.open() as stream:
        frame = list(csv.DictReader(stream))
    require(
        len(frame) == 96
        and all(r["eligible"] == "True" for r in frame)
        and not {r["task"] for r in frame} & p.TASKS.keys(),
        "training overlap",
    )
    z = [features(row) for row in frame]
    y = [(D(r["right_tt"]) / D(r["left_tt"])).ln() for r in frame]
    mu = [average(column) for column in zip(*z, strict=True)]
    sigma = [
        average([(x - m) ** 2 for x in c]).sqrt()
        for c, m in zip(zip(*z, strict=True), mu, strict=True)
    ]
    require(min(sigma) > 0, "constant feature")
    matrix = [[D(1), *step(row, mu, sigma)] for row in z]
    cols = list(zip(*matrix, strict=True))

    def dot(a, b):
        return sum(u * v for u, v in zip(a, b, strict=True))

    normal = [
        [dot(a, b) + (D(4) if i == j and i != 0 else 0) for j, b in enumerate(cols)]
        for i, a in enumerate(cols)
    ]
    target = [dot(a, y) for a in cols]
    beta = solve(normal, target)
    require(
        max(abs(dot(a, beta) - b) for a, b in zip(normal, target, strict=True))
        < D("1e-32"),
        "ridge residual",
    )
    return {
        "features": list(LABELS),
        "training": p.TRAIN,
        "penalty": 4,
        "n": len(frame),
        "mean": list(map(str, mu)),
        "scale": list(map(str, sigma)),
        "beta": list(map(str, beta)),
    }


def adjust(model, row):
    z = step(features(row), map(D, model["mean"]), map(D, model["scale"]))
    intercept, *coeffs = map(D, model["beta"])
    residual = intercept + sum(b * x for b, x in zip(coeffs, z, strict=True))
    period = D(row["left_tt"]) * max(D(0), residual).exp()
    return int(period.to_integral_value(rounding=ROUND_HALF_EVEN))


def select(group, task):
    def hashkey(arm):
        return hashlib.sha256(f"mirror-reference|{task}|{arm}".encode()).digest()

    def difficulty(arm):
        a, b = group[arm], group["signed"]
        delta = [a[key] - b[key] for key in FIRST]
        conflicts = sum(u * v < 0 for u, v in itertools.combinations(delta, 2))
        distance = abs(
            Fraction(a["fpga"], b["fpga"]) - Fraction(a["ideal"], b["ideal"])
        )
        return (conflicts, distance)

    rivals = [m for m in METHODS if m != "signed"]
    return {
        "reference": min(rivals, key=hashkey),
        "challenge": max(rivals, key=difficulty),
    }


def inputs():
    first = binding.reduced("prepare")
    fpga = binding.fpga(
        (DATA / "fpga.json").read_bytes(), (DATA / "fpga.csv").read_bytes()
    )
    panel = {t: {} for t in p.TASKS}
    for (t, m), f, asic in zip(p.JOBS, fpga, first, strict=True):
        require(
            f["rtl_sha256"] == asic["rtl"]
            and asic["proof"] is True
            and all(k not in asic for k in ("left", "right")),
            "premature side or unproved graph",
        )
        check_view(asic["ideal"])
        row = {k: f[k] for k in ("ticks", "depth", "lut", "gates", "adders")}
        row.update(fpga=f["route_ps"], ideal=asic["ideal"]["period_fs"])
        require(
            all(type(v) is int and v > 0 for v in row.values()), "bad positive feature"
        )
        panel[t][m] = row
    return panel


def check_view(v):
    setup, hold = v["setup_slack_fs"], v["hold_slack_fs"]
    require(
        len(setup) == len(hold) == 8
        and all(type(x) is int for x in setup + hold)
        and v["period_fs"] == 20000000 - min(setup) > 0
        and min(hold) == v["hold_fs"],
        "endpoint arithmetic",
    )


def qualifying(side):
    require(set(side["views"]) == set(VIEWS), "missing corner")
    views = side["views"]
    for item in views.values():
        check_view(item)
    primary = (
        side["drc"] == 0
        and all(
            v["signal_annotation"] and not v["missing_checks"] for v in views.values()
        )
        and min(views["tt"]["setup_slack_fs"]) >= 0
        and views["tt"]["hold_fs"] >= 0
    )
    require(primary is side["eligible"], "wrong eligibility")
    strict = (
        primary
        and side["antenna"] == 0
        and all(
            v["limit_violations"] == 0
            and min(v["setup_slack_fs"]) >= 0
            and v["hold_fs"] >= 0
            for v in views.values()
        )
    )
    return bool(strict)


def add_side(pool, stage):
    require(stage in ("left", "right"), "unknown placement")
    matches = binding.reduced(stage)
    before = binding.reduced("prepare")
    flags = {}
    for row, prev in zip(matches, before, strict=True):
        t, m = row["task"], row["method"]
        require({k: v for k, v in row.items() if k != stage} == prev, "changed mapping")
        side = row[stage]
        flags[t, m] = qualifying(side)
        values = pool[t][m]
        for k in VIEWS:
            values[stage + "_" + k] = side["views"][k]["period_fs"]
    return flags


def rank(choices, score):
    return sorted(METHODS, key=lambda m: choices[m][score])


def seal(stage):
    require(stage in ("left", "right"), "bad forecast")
    p.core_check()
    paths = [*binding.ROUTING, *binding.PREDICTION]
    targets = ["prepare"] if stage == "left" else ["prepare", "left"]
    files = [v for k in targets for v in (*binding.tables(k), k + "-run.json")]
    if stage == "right":
        files += ["before-left.json"]
    paths.extend(str((DATA / f).relative_to(p.ROOT)) for f in files)
    anchors = {k: hashfile(p.ROOT / k) for k in paths}
    pool = inputs()
    choices = {}
    out = {
        "schema": "mirror-choice-1",
        "prior_to": stage,
        "device_tested": False,
        "approval": False,
        "method_order": list(METHODS),
        "hashes": anchors,
        "features": pool,
        "decisions": choices,
    }
    if stage == "left":
        for t, rows in pool.items():
            choices[t] = {
                "comparisons": select(rows, t),
                "pick": {k: rank(rows, k)[0] for k in (*FIRST, "lut")},
                "fixed": list(METHODS),
            }
    else:
        eligibility = add_side(pool, "left")
        with localcontext() as ctx:
            ctx.prec = 50
            model = fit()
            out["model"] = model
            for t, rows in pool.items():
                for row in rows.values():
                    row["corrected_fs"] = adjust(model, row)
                choices[t] = {
                    "baseline": rank(rows, "left_tt"),
                    "learned": rank(rows, "corrected_fs"),
                    "qualified_left": {m: eligibility[t, m] for m in METHODS},
                }
    return encoded(out)


def verify_before(stage):
    require(stage in ("left", "right"), "unknown stage")
    first = seal("left")
    require(
        first == (DATA / "before-left.json").read_bytes(), "first forecast mismatch"
    )
    print("Verified before-left SHA-256", binding.sha(first), flush=True)
    if stage == "right":
        second = seal("right")
        require(
            second == (DATA / "before-right.json").read_bytes(),
            "second forecast mismatch",
        )
        print("Verified before-right SHA-256", binding.sha(second), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("left", "right"))
    cli.add_argument("--out", type=Path, help="write only to a new file")
    opts = cli.parse_args()
    if opts.out:
        if opts.stage == "right":
            verify_before("left")
        data = seal(opts.stage)
        with opts.out.open("xb") as f:
            f.write(data)
        print("FROZEN", opts.stage, binding.sha(data))
    else:
        verify_before(opts.stage)
