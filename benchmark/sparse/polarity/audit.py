"""Standalone check of the three ridge fits, the choices and both pair samples.

Read the pinned map records and training outcomes. Use pair differences
within each task to verify the normal equations, without fitting a model.
"""

import csv
import hashlib
import json
import zlib
from collections import defaultdict
from fractions import Fraction as Q
from itertools import combinations
from math import lcm
from pathlib import Path

HERE = Path(__file__).resolve().parent
S = HERE.parent
FILTER = S / "fir"
LOCK = "fe1c0fca18145b274bc23ecc291fdf3bc92dbf6e53dad349c4964d4dab307ddd"
PICKS = "1f80a9379906bc1f7d8c6dfd76aeed1631bc76f96786ded074313889e6c9ec0c"
METHODS = [
    "direct",
    "balanced",
    "folded",
    "digits",
    "csa",
    "majority",
    "coupled",
    "weave",
    "contract",
    "sparse",
    "dense",
    "shift",
]
COLS = [f"{k}_{side}_fs" for k in ("tt", "ss", "ff") for side in ("left", "right")]


def need(ok, why):
    if not ok:
        raise ValueError(why)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def report(root, parts):
    rows = {}
    for k in parts:
        part = json.loads(
            zlib.decompress((root / "records" / f"map-{k}.json.z").read_bytes())
        )
        need(
            part["phase"] == "map-" + k and not rows.keys() & part["results"].keys(),
            "lost map partition",
        )
        rows.update(part["results"])
    return rows


def features(x):
    d = x["ideal"]
    p = [20_000_000 - s for s, _ in d["setup"]]
    delay = max(p)
    g = x["logic"]
    need(
        len(p) == len(d["hold"]) == 10
        and delay == d["period_fs"]
        and not d["missing_checks"],
        "coverage",
    )
    area = Q(x["area_um2"]) * 10**6
    need(area.denominator == 1, "area scale")
    return [
        delay * 1000,
        sum(p) * 100,
        (max(p) - min(p)) * 1000,
        min(v for v, _ in d["hold"]) * 1000,
        int(area),
        g["gates"] * 10**7,
        g["depth"] * 10**8,
        g["ticks"] * 10**8,
    ]


def training(source, population, sums):
    tasks = defaultdict(dict)
    with source.open(newline="") as infile:
        for r in csv.DictReader(infile):
            if sums and (r["run"] != "first" or not r["job"]):
                continue
            task = r["case" if sums else "task"]
            name = r["job"]
            y = tuple(int(r[c]) for c in COLS)
            x = features(population[name])
            need(
                r["status"] == ("qualified" if sums else "complete")
                and int(r["ideal_fs" if sums else "mapped_fs"]) * 1000 == x[0],
                "training observation",
            )
            need(tasks[task].setdefault(name, (x, y)) == (x, y), "repeated observation")
    return tasks


def check_weights(table, groups):
    # Sum over unordered row pairs of feature and residual differences.
    # Dividing by n^2 gives a centered covariance with weight 1 per task.
    denominator = lcm(*(len(g) ** 2 for g in groups))
    normal = [[0] * 14 for _ in range(8)]
    for group in groups:
        w = denominator // len(group) ** 2
        for (a, y), (b, z) in combinations(group.values(), 2):
            dx = [i - j for i, j in zip(a, b, strict=True)]
            response = [(i - j) * 1000 - dx[0] for i, j in zip(y, z, strict=True)]
            for row, scale in zip(normal, dx, strict=True):
                for i, n in enumerate(dx + response):
                    row[i] += scale * n * w
    weights = [[Q(v) for v in line] for line in table]
    for i, row in enumerate(normal):
        row[i] += Q(denominator * 10**18, 256)
        for k, col in enumerate(zip(*weights, strict=True)):
            need(
                sum(x * y for x, y in zip(row[:8], col, strict=True)) == row[8 + k],
                "normal equations",
            )
    need(len(weights) == 8 and all(len(r) == 6 for r in weights), "shape")
    return weights


def regret(period):
    return {
        a: max(x - y for b in period.values() for x, y in zip(u, b, strict=True))
        for a, u in period.items()
    }


def panels(task, features):
    def lottery(pair):
        return digest("|".join([task[1], task[3], *pair]).encode("ascii"))

    pairs = sorted(combinations(sorted(features), 2), key=lottery)
    subset = []
    for i, j in pairs[3:]:
        a, b = features[i], features[j]
        if (a[-1] - b[-1]) * (a[0] - b[0]) < 0:
            x = a[0] * b[-1]
            y = a[-1] * b[0]
            subset.append((Q(max(x, y), min(x, y)), (i, j)))
    subset.sort(key=lambda r: (-r[0], lottery(r[1])))
    return {
        "reference": [list(p) for p in pairs[:3]],
        "stress": [list(p) for _, p in subset[:3]],
        "pairs": len(pairs),
        "eligible": len(subset),
    }


def confirm(name, t, rows, models, parents):
    jobs = t["jobs"]
    labels = [k.split("-")[1] for k in jobs]
    need(labels == METHODS[:10] and len(set(jobs)) == 10, "menu order")
    inputs = {j: features(rows[j]) for j in jobs}
    maps = {j: rows[j]["map"] for j in jobs}
    need(maps == t["maps"], "map identity")
    need(
        panels(name, dict(zip(labels, inputs.values(), strict=True))) == t["samples"],
        "pair lottery",
    )
    loss = regret({name + "-" + j.split("-")[1]: z for j, (_, z) in parents.items()})
    need(loss == t["parent_losses_fs"], "old menu loss")
    metrics = {
        "mapped": {j: x[0] for j, x in inputs.items()},
        "area": {j: x[4] for j, x in inputs.items()},
        "ticks": {j: x[7] for j, x in inputs.items()},
        "controls": {j: inputs[j][0] for j in jobs[:6]},
        "parent": loss,
        "direct": {jobs[0]: 0},
    }
    for method, beta in models.items():
        diff = {}
        for j, x in inputs.items():
            dx = [a - b for a, b in zip(x, inputs[jobs[0]], strict=True)]
            diff[j] = [
                (dx[0] + sum(u * z for u, z in zip(dx, col, strict=True))) / 1000
                for col in zip(*beta, strict=True)
            ]
            need(
                [round(z) for z in diff[j]] == t["from_direct_fs"][method][j],
                "contrast",
            )
        metrics[method] = regret(diff)
    winners = {}
    for key, items in metrics.items():
        best = min(items.values())
        ties = [j for j in jobs if items.get(j) == best]
        winners[key] = ties[0]
        need(t["votes"][key] == {"chosen": ties[0], "ties": ties}, "decision " + key)
    a, b = winners["arithmetic"], winners["filter"]
    same = maps[a] == maps[b]
    actual = b if same else winners["mapped"]
    need(
        t["votes"]["agreement"]
        == {"chosen": actual, "same_map": same, "fallback": not same},
        "wrong fallback",
    )
    need(t["votes"].keys() == metrics.keys() | {"agreement"}, "extra comparison")
    return same, actual != winners["mapped"]


def run():
    sealed = (HERE / "freeze.json").read_bytes()
    need(digest(sealed) == LOCK, "lock changed")
    lock = json.loads(sealed)
    for name, pin in {**lock["products"], **lock["code"]}.items():
        need(digest((HERE / name).read_bytes()) == pin, "changed " + name)
    need(lock["products"]["predictions.json"] == PICKS, "predictions")
    forecast = json.loads((HERE / "predictions.json").read_bytes())
    weights = json.loads((HERE / "fit.json").read_bytes())
    first = json.loads((S / "records/predictions.json").read_bytes())["screen"]
    sums = training(S / "fanout/records/timing.csv", first, True)
    filters = training(FILTER / "records/timing.csv", report(FILTER, "abcd"), False)
    need(
        (
            len(sums),
            len(filters),
            sum(map(len, sums.values())),
            sum(map(len, filters.values())),
        )
        == (32, 64, 198, 640),
        "training counts",
    )
    models = {}
    for k, g in (
        ("arithmetic", sums),
        ("filter", filters),
        ("pooled", {**sums, **filters}),
    ):
        models[k] = check_weights(weights["weights"][k], list(g.values()))
    rows = report(HERE, "ab")
    tasks = forecast["tasks"]
    need(
        len(rows) == 160
        and len(tasks) == 16
        and {j for t in tasks.values() for j in t["jobs"]} == rows.keys(),
        "coverage",
    )
    controls = [
        confirm(n, t, rows, models, filters["f" + n[1:]]) for n, t in tasks.items()
    ]
    agreed, changes = map(sum, zip(*controls, strict=True))
    print(
        "Normal equations and ballots verified. Agreements",
        agreed,
        "primary changes",
        changes,
    )
    return agreed, changes


if __name__ == "__main__":
    run()
