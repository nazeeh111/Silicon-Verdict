"""Post hoc challenge of all settings on the historical shortlist panels."""

import argparse
import csv
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from pathlib import Path

from . import data, study
from .data import require

BASE = Path(__file__).resolve().parents[3] / "external" / "shortlist" / "records"


def read(table):
    with (BASE / (table + ".csv")).open(newline="") as f:
        yield from csv.DictReader(f)


def models():
    menus = {row["id"]: row["panel"] for row in read("menus")}
    for row in read("predictions"):
        if row["rule"] != "ridge":
            continue
        nominal = [10**9 + round(Q(row["y" + str(i)])) for i in range(4)]
        require(min(nominal) > 1, "invalid prediction")
        p = data.from_wire(
            [
                "wire-1",
                list("ABCD"),
                [1],
                [[[1, n - 1]] for n in nominal],
                None,
                [50000, 0, 0],
            ]
        )
        yield (
            ".".join([menus[row["id"]], row["id"], row["dut"]]),
            p | {"coupling": "separate"},
        )


def issue(directory, workers):
    directory.mkdir(exist_ok=True, parents=True)
    args = [(directory, key, p) for key, p in models()]
    require(len(args) == 680, "incomplete grid")
    result = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for idx, (name, row) in enumerate(pool.map(study.task, args)):
            result[name] = row
            if idx % 50 == 0:
                print(idx, name, row["adaptive"][0], flush=True)
    require(len(result) == len(args), "duplicates")
    path = directory / "challenge.json"
    if not path.exists():
        data.save(path, result)
    require(data.raw(result) == path.read_bytes(), "changed decisions")
    print(data.digest(result))


def evaluate(result):
    inputs = dict(models())
    require(set(inputs) == set(result), "incomplete")
    menus = {r["id"]: r for r in read("menus")}
    costs = {}
    for r in read("test"):
        q = (r["dut"], r["vdd"], r["vbbn"], r["vbbp"])
        require(
            q not in costs and r["status"] == "ok" and Q(r["frequency"]) > 0,
            "unusable measurement",
        )
        costs[q] = abs(Q(r["vdd_current"])) / Q(r["frequency"]) ** 2
    require(len(costs) == 2720, "grid")
    rows = defaultdict(list)
    for name, p in inputs.items():
        label, idx, dut = name.split(".")
        menu = menus[idx]
        ys = [
            costs[dut, menu["supply"], menu["x" + str(k)], menu["y" + str(k)]]
            for k in range(4)
        ]
        item = result[name]
        require(data.digest(p) == item["model"], "model changed")
        ranges = [
            ((a + b * Q(95, 100)) / y, (a + b * Q(105, 100)) / y)
            for [(a, b)], y in zip(p["lines"], ys, strict=True)
        ]
        fits = max(t[0] for t in ranges) <= min(t[1] for t in ranges)
        r = {"fits": fits, "case": name}
        for method in ("adaptive", "fixed", "greedy", "untested"):
            limit, tree = item[method]
            loss = study.evaluate(tree, p, ys)
            over = loss is not None and loss > Q(limit) - 1
            require(
                not fits or (loss is not None and not over),
                "conditional certificate failed",
            )
            r[method] = (loss, over)
        rows[label].append(r)
    out = {}
    for label, block in rows.items():
        total = len(block)
        ok = [
            row
            for row in block
            if all(
                row[m][0] is not None
                for m in ("adaptive", "fixed", "greedy", "untested")
            )
        ]
        d = {
            "n": total,
            "in_model": sum(r["fits"] for r in block),
            "all_returned": len(ok),
        }
        for method in ("adaptive", "fixed", "greedy", "untested"):
            entries = [r[method][0] for r in block if r[method][0] is not None]
            worst = max(entries)
            d[method] = {
                "held": total - len(entries),
                "mistakes": sum(q > 0 for q in entries),
                "overruns": sum(r[method][1] for r in block),
                "mean_returned_pct": study.pct(sum(entries) / len(entries)),
                "worst_pct": study.pct(worst),
                "worst_case": next(r["case"] for r in block if r[method][0] == worst),
                "mean_common_pct": study.pct(sum(r[method][0] for r in ok) / len(ok)),
            }
        out[label] = d
    return out


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("directory", type=Path)
    a.add_argument("--score", action="store_true")
    a.add_argument("--workers", type=int, default=1)
    args = a.parse_args()
    if args.score:
        print(data.raw(evaluate(data.load(args.directory / "challenge.json"))).decode())
    else:
        issue(args.directory, args.workers)
