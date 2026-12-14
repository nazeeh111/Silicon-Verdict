"""Check endpoint errors, replicated word decisions and choice costs on new layouts."""

import argparse
import gzip
import json
from collections import Counter
from statistics import mean

from benchmark.product.rank import classify, order
from benchmark.product.sources import dump, need, sha
from manufacturing.comparison import ARMS, CORNERS

from . import chains, coverage, fit, recovery

COEFFICIENTS = "bff0f0d9b14e8d0cb8e0ec5a5cc56e8abc8d161e1c19469ae033049f33c8e4c3"
POLICIES = ("sta", *fit.METHODS)
ASSIGNED = ("base", "exchange")
PRODUCT = ("mask", "maskwide")


def compare(a, b):
    observed = [x["sta"] for x in (a, b)]
    truth = order(*observed)
    changes = {}
    for key in fit.METHODS:
        sign = order(a[key], b[key])
        penalty = observed[int(sign > 0)] - min(observed) if sign else None
        changes[key] = {
            "outcome": classify(sign, truth),
            "prediction": sign,
            "excess_fs": penalty,
            "excess_pct": 100 * penalty / min(observed) if sign else None,
        }
    return {"observed": truth, "results": changes}


def populations(key):
    if key in PRODUCT:
        labels = chains.labels()
        return {
            labels[i] + "/" + labels[j]: [*chains.banks(i), *chains.banks(j)]
            for i, j in chains.COMPARISONS
        }
    if key in ASSIGNED:
        from asic.deployment import panel

        doc, _ = panel.check()
        lanes = doc["assignment"][key]
        return {
            k: [
                int(i)
                for role in ("first", "second")
                for i in map(str, panel.LANES)
                if lanes[i]["arm"] == k and lanes[i]["role"] == role
            ]
            for k in panel.ARMS
        }
    need(key in recovery.GROUPS["sensitivity"], "unknown layout")
    return {k: list(v) for k, v in ARMS.items()}


def score(key, rows, arms, weights):
    data = {r["end"]: r for r in rows}
    n = 16 if key in PRODUCT else 8
    lanes = range(6) if n == 16 else range(2, 14)
    body = {
        i: {"sta": data[i]["period_fs"], **fit.prediction(weights, data[i])}
        for j in lanes
        for i in range(n * j, n * j + n)
    }
    need(
        len(body) == 96
        and len(data) == len(rows)
        and all(min(z.values()) > 0 for z in body.values()),
        "incomplete endpoints",
    )
    errors = {}
    for policy in fit.METHODS:
        diff = {j: r[policy] - r["sta"] for j, r in body.items()}
        worst = max(diff, key=lambda j: abs(diff[j]))
        errors[policy] = {
            "mae_fs": mean(map(abs, diff.values())),
            "bias_fs": mean(diff.values()),
            "max_error_fs": abs(diff[worst]),
            "worst_bit": worst,
        }
    costs = {
        str(i): {k: max(body[j][k] for j in range(n * i, n * i + n)) for k in POLICIES}
        for i in lanes
    }
    results = {}
    for name, indices in arms.items():
        need(len(set(indices)) == len(indices) == 4, "replicas")
        items = [costs[str(i)] for i in indices]
        maximum = [
            {m: max(items[i][m], items[i + 1][m]) for m in POLICIES} for i in (0, 2)
        ]
        results[name] = {"banks": indices, "larger": maximum, **compare(*maximum)}
    summary = {
        k: dict(Counter(r["results"][k]["outcome"] for r in results.values()))
        for k in fit.METHODS
    }
    return {
        "errors": errors,
        "banks": costs,
        "cases": results,
        "tallies": summary,
        "endpoint_fs": {str(i): v for i, v in sorted(body.items())},
    }


def compiler(key, fetch):
    from asic.accumulator.study import unpack
    from asic.deployment import audit, delivery
    from asic.recurrence import archives

    receipt = audit.p.RECORDS / key / ("feedback-" + key + ".json")
    need(sha(receipt.read_bytes()) == audit.PINS[key], "unbound layout timing")
    raw = archives.raw(json.loads(receipt.read_bytes()), "feedback-" + key, fetch)
    views = unpack(json.loads(raw[audit.PREFIX + "views.json"]))["timing"]
    result = recovery.assessment(delivery.record(key, fetch), views)
    return {"trials": {key: result}, "physical": False, "approved": False}


def report(group, record=False, raw=False, fetch=False):
    weights = fit.run()
    need(COEFFICIENTS == sha(dump(weights)), "unissued parameter set")
    if group == "sensitivity":
        inputs = recovery.check(group, raw, fetch)
    elif group in ASSIGNED:
        src = coverage.OUTPUT / ("timing-" + group + ".json.gz")
        if record or raw or fetch:
            body = dump(compiler(group, fetch))
            if record and not src.exists():
                coverage.save(src, gzip.compress(body, mtime=0), True)
            need(gzip.decompress(src.read_bytes()) == body, "unmatched program timing")
        inputs = json.loads(gzip.decompress(src.read_bytes()))
    else:
        from . import trials

        inputs = trials.delay_inputs(group, raw, fetch)
    out = {
        "forecast": COEFFICIENTS,
        "source": sha(dump(inputs)),
        "protocol": fit.PLAN,
        "group": group,
        "physical": False,
        "approved": False,
        "conditional_on_reported_path": True,
        "results": {},
    }
    for key, data in inputs["trials"].items():
        need(key in fit.TARGETS, "wrong target")
        arms = populations(key)
        result = {}
        for c in CORNERS:
            results = score(key, data["views"][c]["rows"], arms, weights["weights"][c])
            result[c] = results
            print(key, c, [round(results["errors"][m]["mae_fs"]) for m in fit.METHODS])
        out["results"][key] = result
    coverage.save(coverage.OUTPUT / ("transfer-" + group + ".json"), dump(out), record)
    return out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("group", choices=("sensitivity", *ASSIGNED, *PRODUCT))
    for opt in ("raw", "record", "fetch"):
        cli.add_argument("--" + opt, action="store_true")
    args = cli.parse_args()
    report(args.group, args.record, args.raw, args.fetch)
