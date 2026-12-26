"""Estimate relative timing without any four-term post-route input.

The rows are circuit implementations. Weight one whole task by one, even
when more methods solve it or several labels point at an identical source.
All arithmetic used for a decision is integral or rational.
"""

import csv
import json
from collections import defaultdict
from fractions import Fraction as Q
from math import lcm

from .. import choices
from ..program import HERE as PARENT
from ..program import need, sha
from . import frame as F

TRAIN = PARENT / "fanout/records/timing.csv"
TRAIN_PIN = "efb8c3d52c8c579f2b5ceab4ca6ff1e7d44cac9c80985944d92a650252883d1d"
COLUMNS = tuple(f"{v}_{s}_fs" for v in ("tt", "ss", "ff") for s in ("left", "right"))
NAMES = (
    "mapped_ns",
    "mean_ns",
    "range_ns",
    "hold_ns",
    "area_1000um2",
    "gates_100",
    "depth_10",
    "ticks_10",
)
D = len(NAMES)
K = len(COLUMNS)
PENALTIES = ("1/4096", "1/256", "1/16", "1", "infinity")
FIXED = "1/16"
SCALE = 10**9
FS = 1000


def inputs(row):
    ideal = row["ideal"]
    simple = row["logic"]
    times = [20000000 - slack for slack, _ in ideal["setup"]]
    need(
        len(times) == 10
        and max(times) == ideal["period_fs"]
        and ideal["hold_fs"] == min(x[0] for x in ideal["hold"])
        and len(ideal["hold"]) == 10,
        "path statistics",
    )
    area = Q(row["area_um2"]) * 10**6
    need(area.denominator == 1 and area > 0, "area resolution")
    return (
        max(times) * FS,
        sum(times) * 100,
        (max(times) - min(times)) * FS,
        ideal["hold_fs"] * FS,
        int(area),
        simple["gates"] * 10**7,
        simple["depth"] * 10**8,
        simple["ticks"] * 10**8,
    )


def training():
    need(
        sha(TRAIN) == TRAIN_PIN and sha(choices.PREDICTION) == choices.PIN,
        "training identities",
    )
    old = json.loads(choices.PREDICTION.read_bytes())
    curves = defaultdict(dict)
    with TRAIN.open(newline="") as f:
        for r in csv.DictReader(f):
            if r["run"] != "first":
                continue
            task = r["case"]
            name = r["job"]
            available = old["cohorts"]["first"][task]["available"]
            if not name:
                need(
                    r["status"] == "unsolved" and r["label"] not in available,
                    "unexplained omission",
                )
                continue
            row = old["screen"][name]
            need(
                r["status"] == "qualified"
                and r["interpretation"] == "branch"
                and available[r["label"]] == name
                and name.startswith(task + "-")
                and row["ideal"]["period_fs"] == int(r["ideal_fs"]),
                "source or timing drift",
            )
            point = (inputs(row), tuple(int(r[k]) for k in COLUMNS))
            need(curves[task].setdefault(name, point) == point, "alias mismatch")
    need(
        len(curves) == 32
        and sum(map(len, curves.values())) == 198
        and all(
            set(curves[k]) == set(t["available"].values())
            for k, t in old["cohorts"]["first"].items()
        ),
        "training population",
    )
    return dict(sorted(curves.items()))


def moment(group):
    # n^2 times the centered cross-product with weight 1/n.
    rows = [[*x, *[t * FS - x[0] for t in periods]] for x, periods in group.values()]
    n = len(rows)
    sums = list(map(sum, zip(*rows, strict=True)))
    return n, [
        [n * sum(r[a] * r[b] for r in rows) - sums[a] * sums[b] for b in range(D + K)]
        for a in range(D)
    ]


def linear(system):
    # Joint elimination with six right-hand sides. Every finite penalty is
    # strictly positive, so each leading principal minor is positive.
    a = [list(map(Q, row)) for row in system]
    for col in range(D):
        p = a[col][col]
        need(p > 0, "nonpositive pivot")
        a[col] = [v / p for v in a[col]]
        for i in range(D):
            if i != col:
                k = a[i][col]
                if k:
                    a[i] = [v - k * w for v, w in zip(a[i], a[col], strict=True)]
    return [row[D:] for row in a]


def fit(moments, penalty):
    need(penalty in PENALTIES and moments, "unknown penalty or no training tasks")
    if penalty == "infinity":
        return [[Q(0)] * K for _ in range(D)]
    weight = lcm(*(n * n for n, _ in moments))
    block = [
        [
            sum(matrix[a][b] * (weight // (n * n)) for n, matrix in moments)
            for b in range(D + K)
        ]
        for a in range(D)
    ]
    for i in range(D):
        block[i][i] += weight * SCALE * SCALE * Q(penalty)
    return linear(block)


def loss(values):
    need(values and all(len(xs) == K for xs in values.values()), "incomplete contexts")
    floors = list(map(min, zip(*values.values(), strict=True)))
    return {
        name: max(t - best for t, best in zip(xs, floors, strict=True))
        for name, xs in values.items()
    }


def pick(metric):
    small = min(metric.values())
    tied = sorted(
        [k for k, v in metric.items() if v == small],
        key=lambda k: F.priority(k.split("-", 1)[-1]),
    )
    return {"chosen": tied[0], "ties": tied}


def predict(xs, beta):
    # Taking differences from Direct cancels both within-task means.
    den = lcm(*(v.denominator for r in beta for v in r))
    mult = [[int(z * den) for z in r] for r in beta]
    raw = {}
    for name, x in xs.items():
        raw[name] = [
            x[0] * den + sum(b[k] * v for b, v in zip(mult, x, strict=True))
            for k in range(K)
        ]
    (base,) = [r for k, r in raw.items() if k.endswith("-direct")]
    delta = {k: [v - b for v, b in zip(r, base, strict=True)] for k, r in raw.items()}
    return pick(loss(delta)), delta, den * FS


def train():
    points = training()
    moments = {label: moment(g) for label, g in points.items()}
    costs = {}
    ballots = {}
    weights = {}
    for penalty in PENALTIES:
        votes = {}
        splits = []
        for p in range(4):
            stem = f"p{p}m"
            calibration = [v for k, v in moments.items() if not k.startswith(stem)]
            held = {k: v for k, v in points.items() if k.startswith(stem)}
            need(len(calibration) == 24 and len(held) == 8, "overlapping fold")
            model = fit(calibration, penalty)
            total = 0
            for k, g in held.items():
                vote, _, _ = predict({j: x for j, (x, y) in g.items()}, model)
                value = loss({j: y for j, (x, y) in g.items()})[vote["chosen"]]
                votes[k] = {**vote, "loss_fs": value}
                total += value
            splits.append(total)
        costs[penalty] = splits
        ballots[penalty] = votes
    winner = min(PENALTIES, key=lambda key: (sum(costs[key]), -PENALTIES.index(key)))
    for which in dict.fromkeys((FIXED, winner)):
        weights[which] = fit(list(moments.values()), which)
    doc = {
        "schema": "sv-four-term-fit-v1",
        "physical": False,
        "approved": False,
        "plan": F.PLAN,
        "map": choices.PIN,
        "routed": TRAIN_PIN,
        "units": "fs",
        "features": NAMES,
        "contexts": COLUMNS,
        "selected": winner,
        "sum_by_fold": costs,
        "validation": ballots,
        "beta": {k: [[str(t) for t in r] for r in rows] for k, rows in weights.items()},
    }
    return doc, weights


if __name__ == "__main__":
    doc, _ = train()
    for k, d in doc["sum_by_fold"].items():
        print(k, d, sum(d), "fs")
    print("Selected", doc["selected"])
