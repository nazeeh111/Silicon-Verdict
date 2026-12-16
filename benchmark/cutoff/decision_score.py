"""Replay charged queries, retain their certificates and score the fixed census."""

import argparse
import math
import random
from collections import Counter
from fractions import Fraction as Q

import cohort as c
import policy as p
import receipts_cutoff as audit

need = c.require
TRACE = c.DATA / "proofs.json"
OUT = c.DATA / "results.json"
SCOPE = {
    **c.FACTS,
    "measured_devices": 0,
    "calls": "counterfactual",
}


def mean(a):
    return sum(a, Q()) / len(a)


def describe(a):
    return {"mean": mean(a), "minimum": min(a), "maximum": max(a)}


def contrast(delta):
    n = len(delta)
    rng = random.Random(881760)
    totals = sorted(
        sum(delta[rng.randrange(n)] for _ in range(n)) for _ in range(10000)
    )
    out = {
        **describe(delta),
        "total": sum(delta),
        "lower": sum(i < 0 for i in delta),
        "equal": delta.count(0),
        "higher": sum(i > 0 for i in delta),
        "histogram": dict(Counter(delta)),
        "resampled": [Q(totals[j], n) for j in (249, 9749)],
    }
    out["delete_one"] = (
        None
        if n < 2
        else [Q(sum(delta) - max(delta), n - 1), Q(sum(delta) - min(delta), n - 1)]
    )
    return out


def from_profiles(fit):
    records = {}
    for m, points in fit["profiles"].items():
        for x in points:
            row = records.setdefault(x["task"], {"costs": {}, "descriptors": {}})
            row["descriptors"][m] = x["descriptor"]
            row["costs"][m] = [x["descriptor"]["ideal"] + d for d in x["discrepancy"]]
    need(len(records) == 32 and p.fit(records) == fit["fixed"], "training order")
    return records


def order_totals(cases):
    totals = {m: [0] * 24 for m in p.METHODS}
    for case in cases.values():
        threshold = None
        for m in p.rank(case["descriptors"]):
            vector = case["costs"][m]
            if threshold is not None:
                for j, order in enumerate(p.PERMUTATIONS):
                    totals[m][j] += p.cost(order, vector, threshold)
            threshold = min(threshold or p.LIMIT, max(vector))
    return totals


def sensitivity(fit, cases):
    old = from_profiles(fit)
    before = order_totals(old)
    after = order_totals(cases)
    indices = {
        m: [i for i, u in enumerate(v) if u == min(v)] for m, v in before.items()
    }
    first = 4 * len(cases)
    # Exact convolution counts every combination of development-optimal ties.
    hist = Counter({first: 1})
    for m in p.METHODS:
        costs = Counter(after[m][j] for j in indices[m])
        new = Counter()
        for score, times in hist.items():
            for add, n in costs.items():
                new[score + add] += times * n
        hist = new
    need(sum(hist.values()) == math.prod(len(v) for v in indices.values()), "tie count")
    return {
        "train_costs": before,
        "test_costs": after,
        "minimizing_orders": {
            m: [list(p.PERMUTATIONS[j]) for j in li] for m, li in indices.items()
        },
        "train_total": 4 * len(old) + sum(min(a) for a in before.values()),
        "test_hindsight_total": first + sum(min(a) for a in after.values()),
        "hindsight_order": p.fit(cases),
        "tied_totals": dict(hist),
        "registered_total": first + sum(after[m][indices[m][0]] for m in p.METHODS),
    }


def census(book, issued, panels):
    valid = {}
    bad = {}
    for t in book["sample"]:
        routes = {
            s: {m: panel.get(t + "_" + m) for m in p.METHODS}
            for s, panel in panels.items()
        }
        table, issues = c.costs_for(routes)
        if issues:
            bad[t] = issues
            continue
        valid[t] = {"costs": table, "descriptors": issued["descriptors"][t]}
    return valid, bad


def evaluate(case, fit, predictions):
    descriptors = case["descriptors"]
    table = case["costs"]
    order = p.rank(descriptors)
    need(order == predictions["visit"], "different pre-layout order")
    trial = {}
    for method in p.STRATEGIES:
        log = []

        def phone(m, j, log=log):
            period = table[m][j]
            log.append([m, j, period])
            return period

        outcome = p.run(descriptors, phone, fit, method)
        need(
            outcome["trace"] == log and p.authenticate(outcome, table),
            "off-ledger query",
        )
        trial[method] = outcome
    witness = p.witness(case)
    p.authenticate(witness, table)
    values = {m: max(table[m]) for m in p.METHODS}
    optimum = min(values.values())
    won = [m for m in order if values[m] == optimum]
    need(
        all(
            row["optimum"] == optimum
            and row["winner"] == won[0]
            and 8 <= row["calls"] <= 20
            for row in [*trial.values(), witness]
        ),
        "incorrect decision",
    )
    choices = {
        **{m: m for m in p.METHODS},
        **predictions["pick"],
        **predictions["pairs"],
    }
    regrets = {k: Q(100 * (values[m] - optimum), optimum) for k, m in choices.items()}
    need(len(regrets) == 20 and choices["ideal"] == order[0], "choices")
    return {
        "formal": trial,
        "attaining": won,
        "optimum": optimum,
        "witness": witness,
        "random": p.expectation(case),
        "excess_percent": regrets,
    }


def assess(book, fit, forecast, panels):
    expected = book["sample"]
    need(
        len(expected) == len(set(expected)) == 88
        and set(expected) == set(forecast["descriptors"]) == set(forecast["selected"])
        and fit["fixed"] == forecast["fixed"],
        "test roster",
    )
    cases, excluded = census(book, forecast, panels)
    proofs = {k: evaluate(q, fit, forecast["selected"][k]) for k, q in cases.items()}
    collected = all(
        t + "_" + m in panels.get(k, {}) and "failure" not in panels[k][t + "_" + m]
        for t in expected
        for m in p.METHODS
        for k in p.CONTEXTS
    )
    meta = {
        **SCOPE,
        "all_layouts_collected": collected,
        "eligible": len(proofs),
        "withheld": excluded,
        "expected": 88,
        "planned_layouts": 1760,
        "charged_maps_per_function": 5,
    }
    phase = None
    if proofs:
        calls = {
            k: [v["formal"][k]["calls"] for v in proofs.values()] for k in p.STRATEGIES
        }
        comparison = sensitivity(fit, cases)
        need(
            comparison["registered_total"] == sum(calls["historical"]),
            "fitted schedule accounting",
        )
        losses = {
            k: [v["excess_percent"][k] for v in proofs.values()]
            for k in next(iter(proofs.values()))["excess_percent"]
        }
        rates = {k: {**describe(v), "optima": v.count(0)} for k, v in losses.items()}
        phase = {
            "policies": {
                k: {
                    **describe(v),
                    "total": sum(v),
                    "histogram": dict(Counter(v)),
                    "above_floor": sum(v) - 8 * len(v),
                }
                for k, v in calls.items()
            },
            "excess_percent": rates,
            "random": describe([v["random"] for v in proofs.values()]),
            "fixed": comparison,
            "contrasts": {
                k: contrast(
                    [v - u for u, v in zip(base, calls["adaptive"], strict=True)]
                )
                for k, base in calls.items()
                if k != "adaptive"
            },
            "floor": 8 * len(proofs),
            "full_search": 20 * len(proofs),
        }
    answer = None if excluded else phase["contrasts"]["historical"]["total"] < 0
    return {
        **meta,
        "hypothesis_met": answer,
        "census": None if excluded else phase,
        "diagnostic": phase if excluded else None,
    }, {**SCOPE, "excluded": excluded, "proofs": proofs}


def main(write):
    summary, proofs = assess(*audit.all_tables())
    stamp = c.f.hashfile(audit.LOCK)
    summary["evidence_sha256"] = proofs["evidence_sha256"] = stamp
    c.keep(TRACE, c.previous.verdict.clean(proofs), write)
    summary["proofs_sha256"] = c.f.hashfile(TRACE)
    c.keep(OUT, c.previous.verdict.clean(summary), write)
    print(
        summary["eligible"],
        "eligible functions. Primary prediction",
        summary["hypothesis_met"],
    )
    if summary["census"]:
        result = summary["census"]
        print({k: v["total"] for k, v in result["policies"].items()})
        print("Adaptive minus historical", result["contrasts"]["historical"])
    print("No physical evidence. HOLD.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--issue", action="store_true")
    main(cli.parse_args().issue)
