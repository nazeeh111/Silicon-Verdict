"""Reproduce the frozen comparison study. Plan before reading any measured responses."""

import argparse
import csv
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal, localcontext
from fractions import Fraction as F
from pathlib import Path

from . import check, data, panel, solver
from .data import require

HERE = Path(__file__).resolve().parent
EXTERNAL = HERE.parents[2] / "external" / "darus" / "data"


def pin(name):
    source = HERE.parents[2] / name
    sha = hashlib.sha256(source.read_bytes()).hexdigest()
    require(sha + "  " + name + "\n" in (HERE / "plan.md").read_text(), "input changed")
    return source


def table(name):
    cells = {}
    with pin("external/darus/data/" + name + ".csv").open(newline="") as f:
        for row in csv.DictReader(f):
            key = tuple(int(row[n]) for n in ("vdd", "vbbn", "vbbp"))
            group = cells.setdefault(key, {})
            i = int(row["dut"])
            require(i not in group, "duplicate device")
            group[i] = row
    require(
        len(cells) == 354 and all(set(g) == set(range(6, 11)) for g in cells.values()),
        "incomplete settings",
    )
    return cells


def design(g, method):
    with localcontext() as ctx:
        ctx.prec = 60
        values = [Decimal(g[i][method]) for i in range(6, 11)]
        slopes = [round(10**9 * (max(values) - v).exp()) for v in values]
    p = data.from_wire(
        [
            "wire-1",
            ["D" + str(i) for i in range(6, 11)],
            [1],
            [[[1, b]] for b in slopes],
            None,
            [50000, 0, 0],
        ]
    )
    p["coupling"] = "separate"
    return p


def inputs(which):
    if which == "routes":
        for name in ("live-paths", "paths"):
            pin("bench/filter/stress/" + name + ".json")
        for key, wire in data.routes():
            for mode in ("shared", "one-free", "separate"):
                yield key + "." + mode, data.from_wire(wire) | {"coupling": mode}
    else:
        for key, group in sorted(table("forecasts").items()):
            for method in ("central", "learned"):
                yield method + "." + ".".join(map(str, key)), design(group, method)


def greedy(s, state=()):
    f, i = s.stop(state)
    options = []
    if f > 1:
        for u in s.available(state):
            children = s.children(state, u)
            if len(children) == 2:
                options.append((max(s.stop(c)[0] for c in children), s.tests[u][5], u))
    if not options:
        return f, {"choose": i}
    u = min(options)[-1]
    a, b = [greedy(s, solver.more(state, u, bit)) for bit in (0, 1)]
    return max(a[0], b[0]), {"test": u, "branches": [a[1], b[1]]}


def compute(p):
    s = solver.Solver(p)
    d = s.proof()
    fixed = panel.panel(s)
    stop, i = s.stop(())
    g, tree = greedy(s)
    require(
        g == s.baseline(True) and F(fixed["ratio"]) == s.baseline(), "controls disagree"
    )
    require(F(d["ratio"]) <= min(g, F(fixed["ratio"])) <= stop, "ordering")
    return {
        "adaptive": d,
        "fixed": fixed,
        "greedy": {"ratio": str(g), "strategy": tree},
        "untested": {"ratio": str(stop), "strategy": {"choose": i}},
    }


def task(spec):
    directory, key, p = spec
    path = directory / (key + ".json")
    if path.exists():
        obj = data.load(path)
        require(obj == compute(p), "changed prior work")
    else:
        obj = compute(p)
    for mode in ("adaptive", "fixed"):
        check.verify(p, obj[mode])
    if not path.exists():
        data.save(path, obj)
    return key, {
        "model": data.digest(p),
        "proof": data.digest(obj),
        **{k: [u["ratio"], u["strategy"]] for k, u in obj.items()},
    }


def issue(which, directory, workers):
    directory.mkdir(parents=True, exist_ok=True)
    args = [(directory, k, p) for k, p in inputs(which)]
    require(len(args) == (111 if which == "routes" else 708), "incomplete run")
    doc = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for idx, (key, rec) in enumerate(pool.map(task, args)):
            doc[key] = rec
            if idx % 20 == 0:
                print(idx, key, rec["adaptive"][0], rec["fixed"][0], flush=True)
    where = directory / (which + ".json")
    if not where.exists():
        data.save(where, doc)
    require(where.read_bytes() == data.raw(doc), "issue file changed")
    print("Verified", which, len(doc), data.digest(doc))


def evaluate(tree, p, periods):
    while "test" in tree:
        i, j, a, b, _, _ = p["tests"][tree["test"]]
        bit = int(periods[i] * b > periods[j] * a)
        tree = tree["branches"][bit]
        if tree is None:
            return None
    return periods[tree["choose"]] / min(periods) - 1


def pct(q):
    return f"{float(100 * q):.6f}"


def summary(directory):
    results = {}
    for which in ("routes", "devices"):
        issued = data.load(directory / (which + ".json"))
        models = dict(inputs(which))
        require(set(issued) == set(models), "incomplete run")
        for key, p in models.items():
            item = data.load(directory / (key + ".json"))
            require(
                data.digest(item) == issued[key]["proof"]
                and data.digest(p) == issued[key]["model"]
                and all(
                    [item[k]["ratio"], item[k]["strategy"]] == issued[key][k]
                    for k in item
                ),
                "issue mismatch",
            )
        results[which] = issued
        print(which, data.digest(issued))
    observations = table("test")
    groups = {}
    for which, rows in results.items():
        for key, row in rows.items():
            category = key.split(".")[-1 if which == "routes" else 0]
            g = groups.setdefault(category, [])
            rec = {
                name: F(row[name][0]) - 1
                for name in ("adaptive", "fixed", "greedy", "untested")
            }
            if which == "devices":
                k = tuple(map(int, key.split(".")[1:]))
                p = models[key]
                measurements = observations[k]
                require(
                    all(r["state"] == "ok" for r in measurements.values()),
                    "measurement status",
                )
                period = [1 / F(measurements[i]["frequency"]) for i in range(6, 11)]
                lows, highs = zip(
                    *[
                        ((a + b * F(19, 20)) / y, (a + b * F(21, 20)) / y)
                        for [(a, b)], y in zip(p["lines"], period, strict=True)
                    ],
                    strict=True,
                )
                rec["covered"] = max(lows) <= min(highs)
                for name in ("adaptive", "fixed", "greedy", "untested"):
                    loss = evaluate(row[name][1], p, period)
                    require(
                        not rec["covered"] or (loss is not None and loss <= rec[name]),
                        "certified replay failed",
                    )
                    rec[name + "_measured"] = loss
            g.append(rec)
    out = {}
    for k, rows in groups.items():
        stats = {
            "n": len(rows),
            "beats_fixed": sum(v["adaptive"] < v["fixed"] for v in rows),
            "beats_greedy": sum(v["adaptive"] < v["greedy"] for v in rows),
            "beats_untested": sum(v["adaptive"] < v["untested"] for v in rows),
        }
        if "covered" in rows[0]:
            stats["in_model"] = sum(v["covered"] for v in rows)
        for m in ("adaptive", "fixed", "greedy", "untested"):
            rates = [r[m] for r in rows]
            t = stats[m] = {
                "worst_pct": pct(max(rates)),
                "mean_bound_pct": pct(sum(rates) / len(rates)),
            }
            if "in_model" in stats:
                y = [r[m + "_measured"] for r in rows]
                valid = [x for x in y if x is not None]
                t.update(
                    held=len(y) - len(valid),
                    overruns=sum(
                        x is not None and x > b for x, b in zip(y, rates, strict=True)
                    ),
                    mean_observed_pct=pct(sum(valid) / len(valid)),
                    worst_observed_pct=pct(max(valid)),
                )
        out[k] = stats
    print(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("action", choices=["devices", "routes", "score"])
    a.add_argument("directory", type=Path)
    a.add_argument("--workers", type=int, default=1)
    opts = a.parse_args()
    if opts.action == "score":
        summary(opts.directory)
    else:
        issue(opts.action, opts.directory, opts.workers)
