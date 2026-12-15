"""Audit one execution or compare the 88 held-out choices without replacing missing data."""

import argparse
import math
import random
from fractions import Fraction
from statistics import mean

import runner
from issuance import DATA, SIDES, c, encoded, hashfile, require, sha
from runner import POLICIES, book, judgment, study

CONTRASTS = (
    ("split", "learned"),
    ("adaptive", "split"),
    ("anchor", "split"),
    ("corrected", "split"),
    ("analytic", "split"),
    ("conventional", "split"),
)
TABLE = DATA / "costs.csv"
RESULT = DATA / "result.json"


def select(task, options, forecasts):
    require(
        set(offers := forecasts.keys()) == set(POLICIES)
        and set(options) == set(c.METHODS),
        "offer set",
    )
    oracle = judgment.winners(options)
    for key in offers:
        f = forecasts[key]
        a, b = f["partners"]
        require(options[a]["rtl"] != options[b]["rtl"], "second source")
        periods = [options[m]["mapped_fs"] for m in (a, b)]
        require(
            f["mapped_fs"] == periods
            and f["select"] == (a if periods[0] <= periods[1] else b),
            "pre-route choice drift",
        )
        oracle["pair_" + key] = f["select"]
    scores = judgment.single(options, oracle)
    ready = scores["complete"]
    best = scores["best_available_fs"]

    def describe(label):
        row = options[label]
        t = row["target"]
        return {
            "choice": label,
            "rtl": row["rtl"],
            "mapped": row["mapped"],
            "flags": row["mapped_limits"],
            "period_fs": t,
            "regret_pct": float(Fraction(100 * (t - best), best)) if ready else None,
        }

    return {
        "task": task,
        "complete": ready,
        "best_available_fs": best,
        "distinct": len({r["rtl"] for r in options.values()}),
        "policies": {k: describe(m) for k, m in oracle.items()},
    }


def contrast(records, first, other):
    raw = []
    values = []
    source = graphs = 0
    missing = []
    for row in records:
        x, y = (row["policies"]["pair_" + m] for m in (first, other))
        source += x["rtl"] != y["rtl"]
        graphs += x["mapped"] != y["mapped"]
        if None in (x["period_fs"], y["period_fs"]):
            missing.append(row["task"])
            continue
        delta = x["period_fs"] - y["period_fs"]
        raw.append(delta)
        if row["complete"]:
            values.append(
                (row["task"], Fraction(100 * delta, row["best_available_fs"]))
            )
    result = {
        "changed_rtl": source,
        "changed_mapped": graphs,
        "wins": sum(x < 0 for x in raw),
        "ties": raw.count(0),
        "losses": sum(x > 0 for x in raw),
        "missing": missing,
        "largest_period_loss_fs": max(raw, default=None),
        "usable": len(values),
        "full_delta_pp": None,
        "complete_tasks": None,
    }
    if values:
        worst = max(values, key=lambda x: x[1])
        vector = [v for _, v in values]
        n = len(vector)
        total = sum(vector)
        avg = float(total / n)
        if n == len(records):
            result["full_delta_pp"] = avg
        dropped = [float((total - v) / (n - 1)) for v in vector] if n > 1 else []
        gen = random.Random(65095)
        observations = list(map(float, vector))
        repeat = sorted(
            math.fsum(observations[gen.randrange(n)] for _ in observations) / n
            for _ in range(10_000)
        )
        result["complete_tasks"] = {
            "mean_pp": avg,
            "worst_task": worst[0],
            "worst_pp": float(worst[1]),
            "leave_one_out": [min(dropped), max(dropped)] if dropped else None,
            "sensitivity_95": [repeat[249], repeat[9749]],
        }
    return result


def summarize(ledger, costs, picks):
    require(
        list(costs) == ledger["cohorts"]["north"] + ledger["cohorts"]["south"]
        and len(costs) == 88
        and set(picks) == set(costs),
        "missing or extra tasks",
    )
    with runner.context(ledger):
        results = [select(k, opts, picks[k]) for k, opts in costs.items()]
        flips = judgment.reversals(list(costs.values()))
    metrics = {}
    for rule in results[0]["policies"]:
        items = [x["policies"][rule] for x in results]
        values = [y["regret_pct"] for y in items if y["regret_pct"] is not None]
        metrics[rule] = {
            "usable": len(values),
            "missing": sum(y["period_fs"] is None for y in items),
            "mean_regret_pct": mean(values) if len(values) == 88 else None,
            "conditional_mean_pct": mean(values) if values else None,
            "ideal_flags": sum(y["flags"] > 0 for y in items),
            "worst_pct": max(values, default=None),
        }
    n = sum(z["complete"] for z in results)
    return {
        "n": 88,
        "complete": n,
        "withheld": n != 88,
        "records": results,
        "reversals": flips,
        "policies": metrics,
        "primary": "split_minus_learned",
        "contrasts": {a + "_minus_" + b: contrast(results, a, b) for a, b in CONTRASTS},
    }


def save(path, blob, create):
    if create:
        with path.open("xb") as stream:
            stream.write(blob)
    require(path.read_bytes() == blob, "modified " + path.name)


def audit(args):
    require(not (args.admit or args.record) or args.raw or args.fetch, "raw check")
    require(
        not (args.record and args.side and not args.prepare), "no partial final report"
    )
    batches = {}
    options = {}
    plans = {}
    proof = {}
    numbers = set()
    for side in (args.side,) if args.side else SIDES:
        rows, picks, reports, aliases = runner.inspect(
            side, args.raw, args.fetch, args.admit, args.prepare, args.record
        )
        for phase, summary in reports.items():
            require(summary["run"] not in numbers, "duplicate run")
            numbers.add(summary["run"])
            proof[f"budget-{side}-{phase}"] = summary["receipt"]
        batches[side] = {"reports": reports, "aliases": aliases}
        require(not rows.keys() & options.keys(), "overlapping runs")
        options.update(rows)
        plans.update(picks)
    if args.prepare or args.side:
        return
    require(len(numbers) == 6, "missing runs")
    costs = study.assess.csv_bytes(
        [
            dict(options[t][label], task=t, method=label)
            for t in options
            for label in c.METHODS
        ]
    )
    report = {
        "schema": "sv-split-transfer-1",
        "evidence": "simulated_asic_layout",
        "physical": False,
        "approved": False,
        "arms": list(c.METHODS),
        "protocol": book.PLAN,
        "sources": book.PIN,
        "training": hashfile(book.TRAIN),
        "decisions": {k: hashfile(DATA / k / "partners.json") for k in SIDES},
        "batches": batches,
        "csv": sha(costs),
        "scores": summarize(book.verify(), options, plans),
    }
    for path, blob in (
        (runner.INDEX, encoded(proof)),
        (TABLE, costs),
        (RESULT, encoded(report)),
    ):
        save(path, blob, args.record)
    for key, value in report["scores"]["contrasts"].items():
        print("CONTRAST", key, value)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for a in ("prepare", "raw", "fetch", "admit", "record"):
        p.add_argument("--" + a, action="store_true")
    p.add_argument("--side", choices=SIDES)
    audit(p.parse_args())
