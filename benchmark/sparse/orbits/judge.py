"""Reconstruct the registered first-program estimand and paired diagnostics."""

import argparse
import csv
import io
import json
from collections import Counter
from hashlib import sha256

from asic.recurrence import archives

from .. import issue
from ..program import MODES, RELEASE, canonical, need
from . import frame, run, witness

STAGE = "process-sparse-orbits"
ROOT = frame.HERE / "records"
PIN = {
    "commit": "504e50bf5fadacadbaa6a63dc9ed575ca4d4df1c",
    "run": "51634528465",
    "manifest_sha256": "f90ef47566af18de4f521489b1cc2e8e87e6a60575aab02fdcfc34f35898f41f",
}
PRODUCER = "37f90cf4af7b7a4a4398ef32b114dbf0ab3e7f13"
NAMES = ("environment.json", "trial.json")


def audit(items, receipt):
    meta = archives.check(receipt, STAGE)
    need(meta["head_sha"] == PRODUCER and receipt["pin"] == PIN, "experiment source")
    need(
        meta["files"]
        == {
            issue.PREFIX + k: sha256(canonical(v)).hexdigest() for k, v in items.items()
        },
        "payload digests",
    )
    env = items["environment.json"]
    need(
        env["source"] == RELEASE["source"]
        and env["threads"] == 1
        and env["pytorch"] == "2.9.1+cpu"
        and env["numpy"] == "2.5.5",
        "inference environment",
    )
    return run.validate(items["trial.json"])


def retain():
    receipt, files = archives.seal(PIN["run"], PIN["commit"], STAGE)
    payload = {k: json.loads(files[issue.PREFIX + k]) for k in NAMES}
    audit(payload, receipt)
    archives.retain(receipt, STAGE, files, NAMES, prefix=issue.PREFIX, root=ROOT)


def compare(initial, trial, prices):
    common = []
    aonly = bonly = neither = 0
    optimal = Counter()
    for x, y, p in zip(initial, trial, prices, strict=True):
        need(
            (x is None or x >= p) and (y is None or y >= p),
            "price undercuts certificate",
        )
        optimal[
            "both"
            if x == p and y == p
            else "lost"
            if x == p
            else "gained"
            if y == p
            else "neither"
        ] += 1
        if x is None:
            if y is None:
                neither += 1
            else:
                bonly += 1
        elif y is None:
            aonly += 1
        else:
            common.append(y - x)
    return {
        "optimal": dict(optimal),
        "optimal_change": optimal["gained"] - optimal["lost"],
        "solved": {
            "lost": aonly,
            "gained": bonly,
            "both": len(common),
            "neither": neither,
        },
        "paired_price": {
            "lower": sum(d < 0 for d in common),
            "equal": common.count(0),
            "higher": sum(d > 0 for d in common),
            "sum_change": sum(common),
        },
    }


def merge(original, trial):
    selected = []
    fallback = switched = 0
    for x, y in zip(original, trial, strict=True):
        if y is not None and (x is None or y < x):
            switched += 1
            fallback += int(x is None)
            selected.append(y)
        else:
            selected.append(x)
    return selected, {"changed": switched, "recovered_miss": fallback}


def calculate(records, solutions):
    cases = frame.checked()["cases"]
    prices = [entry["solution"]["charge"] for entry in solutions[:-1]]
    need(
        [r["class"] for r in cases] == [r["case"] for r in solutions[:-1]], "cost order"
    )
    costs = {}
    counts = {}
    for (name, form, b), (v, n) in records.items():
        key = f"{name}_{form}_{b}"
        costs[key] = v
        counts[key] = n
    mixes = {}
    original = "sparse_original_12"
    for form in ("uniform", "weighted"):
        trial = f"sparse_{form}_12"
        label = "original_plus_" + form
        costs[label], mixes[label] = merge(costs[original], costs[trial])
        counts[label] = counts[original] + counts[trial]
    summary = {}
    for name, vector in costs.items():
        differences = [
            x - p for x, p in zip(vector, prices, strict=True) if x is not None
        ]
        need(min(differences) >= 0, "lower bound")
        summary[name] = {
            "states": counts[name],
            "solved": len(differences),
            "optimal": differences.count(0),
            "gap_sum_on_solved": sum(differences),
        }
    pairs = {
        m: compare(costs[m + "_uniform_12"], costs[m + "_weighted_12"], prices)
        for m in MODES
    }
    extras = {
        m: compare(costs[m], costs["original_plus_weighted"], prices)
        for m in ("original_plus_uniform", "sparse_original_24", original)
    }
    buf = io.StringIO()
    file = csv.writer(buf, lineterminator="\n")
    file.writerow(["class_a", "class_b", "output_a", "output_b", "minimum", *costs])
    for i, row in enumerate(cases):
        file.writerow(
            [*row["class"], *row["outputs"], prices[i], *(v[i] for v in costs.values())]
        )
    return {
        "schema": "sv-orbit-scores-1",
        "physical": False,
        "approved": False,
        "cases": len(cases),
        "methods": summary,
        "weight_minus_uniform": pairs,
        "portfolios": mixes,
        "weighted_portfolio_minus": extras,
    }, buf.getvalue().encode()


def replay(raw=False, fetch=False, save=False, lower=False):
    need(not fetch or raw, "use --fetch with --raw")
    payload, receipt = archives.read(STAGE, NAMES, prefix=issue.PREFIX, root=ROOT)
    records = audit(payload, receipt)
    if raw:
        archives.raw(receipt, STAGE, fetch)
    result, table = calculate(records, witness.verify(lower))
    for target, data in (("scores.json", canonical(result)), ("first.csv", table)):
        path = ROOT / target
        if save:
            with path.open("xb") as f:
                f.write(data)
        need(path.read_bytes() == data, "scoring drift")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--lower", action="store_true")
    cli.add_argument("--admit", action="store_true", help=argparse.SUPPRESS)
    opts = cli.parse_args()
    if opts.admit:
        retain()
    doc = replay(opts.raw, opts.fetch, opts.admit, opts.lower)
    print("first prices at the minimum, solved, states")
    for name, z in doc["methods"].items():
        print(name, z["optimal"], z["solved"], z["states"])
    print(doc["weight_minus_uniform"]["sparse"], doc["portfolios"])
