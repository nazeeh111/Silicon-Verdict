"""Exact, paired evaluation of the fixed representation experiment.

All periods are integer femtoseconds. All regrets and differences are
rational percentage points. Empty support has no artificial mean.
"""

import itertools
import math
import random
from collections import Counter
from fractions import Fraction as Q

METHODS = ("signed", "split", "direct", "binary", "fold")
PAIRS = tuple(itertools.combinations(METHODS, 2))
MODES = ("base", "names", "order", "both")
SIDES = ("left", "right")
CORNERS = ("tt", "ff", "ss")
RAW = tuple(a + "-" + b for a, b in itertools.product(MODES, SIDES))
SELECTORS = ("ideal", "calibrated", "ticks", "depth", "fpga")
SEARCH = {
    "representations": [("signed", a) for a in MODES],
    "arithmetic": [(m, "base") for m in METHODS[:4]],
    "arithmetic_fold": [(m, "base") for m in (*METHODS[:3], "fold")],
}


def require(test, msg):
    if not test:
        raise ValueError(msg)


def average(x):
    return sum(x, Q()) / len(x)


def describe(x):
    return {"mean": average(x), "min": min(x), "max": max(x)}


def uncertainty(x):
    """Exact order statistics, O(1) rational operations per resampling group."""
    n = len(x)
    require(n > 0, "empty support")
    total = sum(x, Q())
    omit = [(total - v) / (n - 1) for v in x] if n > 1 else []
    denominator = math.lcm(*(v.denominator for v in x))
    integers = [v.numerator * (denominator // v.denominator) for v in x]
    rng = random.Random(97127)
    draws = sorted(
        sum(integers[rng.randrange(n)] for _ in range(n)) for _ in range(10_000)
    )
    return {
        **describe(x),
        "omit_one": [min(omit), max(omit)] if omit else None,
        "paired_interval": [Q(draws[i - 1], denominator * n) for i in (250, 9750)],
        "wins": sum(v < 0 for v in x),
        "ties": sum(v == 0 for v in x),
        "losses": sum(v > 0 for v in x),
    }


def percent(x, reference):
    return Q(100 * (x - reference), reference)


def tied(values):
    m = min(values.values())
    return [k for k in values if values[k] == m]


def order(a, b):
    if a == b:
        return "tie"
    return "first" if a < b else "second"


def classify(before, after):
    if before == after:
        return "tied_twice" if before == "tie" else "stable"
    if before == "tie":
        return "left_tie"
    if after == "tie":
        return "entered_tie"
    return "reversed"


def pair_report(a, b, cost, by_context, forecasts):
    deltas = {k: by_context[b][k] - by_context[a][k] for k in RAW}
    favor = [order(0, d) for d in deltas.values()]
    signed = cost[b] - cost[a]
    # A strict gap larger than 50 ps is required even at a single point.
    separation = (
        "first"
        if min(deltas.values()) > 50000
        else ("second" if max(deltas.values()) < -50000 else "unresolved")
    )
    after = order(cost[a], cost[b])
    return {
        "max_cost_second_minus_first_fs": signed,
        "min_paired_gap_fs": min(deltas.values()),
        "max_paired_gap_fs": max(deltas.values()),
        "contexts": dict(zip(RAW, favor, strict=True)),
        "robust_25ps": separation,
        "matched_reversal": "first" in favor and "second" in favor,
        "mixed_tie": "tie" in favor and len(set(favor)) > 1,
        "cost_order": after,
        "changes": {
            k: classify(order(p[a], p[b]), after) for k, p in forecasts.items()
        },
        "context_changes": {
            k: classify(order(forecasts["ideal"][a], forecasts["ideal"][b]), v)
            for k, v in zip(RAW, favor, strict=True)
        },
    }


def serialization(x):
    out = {}
    for side in SIDES:
        values = {k: x[k + "-" + side] for k in MODES}
        base = values.pop("base")
        d = {k: v - base for k, v in values.items()}
        out[side] = {
            "deltas_fs": d,
            "interaction_fs": d["both"] - d["names"] - d["order"],
            "range_fs": max(0, *d.values()) - min(0, *d.values()),
        }
    return out


def competition(by_context, hashes):
    def at(option, side):
        m, v = option
        return by_context[m][v + "-" + side]

    limits = {
        s: min(at(k, s) for k in itertools.product(METHODS, MODES)) for s in SIDES
    }
    out = {}
    for variant, options in SEARCH.items():
        score = {opt: at(opt, "left") for opt in options}
        ties = tied(score)
        chosen = ties[0]
        row = {
            "charged_routes": len(options),
            "preparations": len({m for m, _ in options}),
            "distinct_map_bytes": len({hashes[m] for m, _ in options}),
            "left_ties": ["+".join(z) for z in ties],
            "choice": "+".join(chosen),
        }
        for side in SIDES:
            cost = at(chosen, side)
            baseline = at(("signed", "base"), side)
            row[side] = {
                "cost_fs": cost,
                "saved_fs": baseline - cost,
                "improvement": -percent(cost, baseline),
                "oracle_fs": limits[side],
                "excess_fs": cost - limits[side],
                "excess": percent(cost, limits[side]),
            }
        out[variant] = row
    return out


def evaluate(methods, forecast, hashes, routed):
    require(
        tuple(methods) == METHODS and set(hashes) == set(METHODS), "program inventory"
    )
    require(
        set(routed) == set(METHODS)
        and all(set(v) == set(RAW) for v in routed.values()),
        "incomplete task",
    )
    require(
        all(type(x) is int and x > 0 for v in routed.values() for x in v.values()),
        "nonpositive period",
    )
    costs = {m: max(routed[m].values()) for m in METHODS}
    best = min(costs.values())
    worst = max(costs.values())
    strategies = {**{m: m for m in METHODS}, **forecast["pick"], **forecast["pairs"]}
    require(
        set(forecast["pick"]) == set(SELECTORS)
        and set(forecast["pairs"]) == {a + "+" + b for a, b in PAIRS},
        "method menu",
    )
    decisions = {
        key: {
            "pick": m,
            "regret": percent(costs[m], best),
            "extra_fs": costs[m] - best,
            "ties": tied({q: methods[q][key] for q in METHODS})
            if key in SELECTORS
            else (
                tied({q: methods[q]["ideal"] for q in key.split("+")})
                if "+" in key
                else [m]
            ),
        }
        for key, m in strategies.items()
    }
    for key, item in decisions.items():
        require(item["pick"] == item["ties"][0], "unregistered choice " + key)
    a, b = forecast["pick"]["ideal"], forecast["pick"]["calibrated"]
    pred = {k: {m: methods[m][k] for m in METHODS} for k in SELECTORS}
    return {
        "cost_fs": costs,
        "best": tied(costs),
        "span_fs": worst - best,
        "program_loss": percent(worst, best),
        "policies": decisions,
        "changed_label": a != b,
        "changed_map_bytes": hashes[a] != hashes[b],
        "difference": percent(costs[b], best) - percent(costs[a], best),
        "pairs": {
            x + "+" + y: pair_report(x, y, costs, routed, pred) for x, y in PAIRS
        },
        "presentation": {m: serialization(routed[m]) for m in METHODS},
        "search": competition(routed, hashes),
    }


def summary(tasks):
    if not tasks:
        return None
    values = list(tasks.values())
    comparison = uncertainty([row["difference"] for row in values])
    comparison.update(
        changed_label=sum(row["changed_label"] for row in values),
        changed_map_bytes=sum(row["changed_map_bytes"] for row in values),
        largest_program_loss=max(row["program_loss"] for row in values),
        largest_program_span_fs=max(row["span_fs"] for row in values),
    )
    strategies = {}
    for k in values[0]["policies"]:
        rows = [row["policies"][k] for row in values]
        strategies[k] = {
            **describe([q["regret"] for q in rows]),
            "attains_minimum": sum(q["extra_fs"] == 0 for q in rows),
            "prediction_ties": sum(len(q["ties"]) > 1 for q in rows),
            "picks": dict(Counter(q["pick"] for q in rows)),
            "delay_penalty_fs": describe([q["extra_fs"] for q in rows]),
        }
    pairs = {}
    for a, b in PAIRS:
        k = a + "+" + b
        rows = [v["pairs"][k] for v in values]
        pairs[k] = {
            "max_cost_order": dict(Counter(z["cost_order"] for z in rows)),
            "forecast_vs_cost": {
                j: dict(Counter(z["changes"][j] for z in rows)) for j in SELECTORS
            },
            "robust_25ps": dict(Counter(z["robust_25ps"] for z in rows)),
            "cross_context_reversals": sum(z["matched_reversal"] for z in rows),
            "cross_context_tie_changes": sum(z["mixed_tie"] for z in rows),
            "ideal_vs_individual": {
                j: dict(Counter(z["context_changes"][j] for z in rows)) for j in RAW
            },
        }
    contexts = [
        (task, m, side, row["presentation"][m][side])
        for task, row in tasks.items()
        for m in METHODS
        for side in SIDES
    ]

    def largest(key):
        t, m, s, r = max(contexts, key=lambda it: abs(key(it[3])))
        return {"task": t, "method": m, "side": s, "value": key(r)}

    spreads = {
        "contexts": len(contexts),
        "range_fs": describe([z["range_fs"] for *_, z in contexts]),
        "max_range_fs": largest(lambda z: z["range_fs"]),
        "unchanged": sum(z["range_fs"] == 0 for *_, z in contexts),
        "beyond_50ps": sum(z["range_fs"] > 50000 for *_, z in contexts),
        "range_beats_task_span": sum(
            z["range_fs"] > tasks[t]["span_fs"] for t, _, _, z in contexts
        ),
        "by_change": {
            m: {
                "delta_fs": describe([z["deltas_fs"][m] for *_, z in contexts]),
                "nonzero": sum(z["deltas_fs"][m] != 0 for *_, z in contexts),
                "max_abs_witness_fs": largest(lambda z, which=m: z["deltas_fs"][which]),
            }
            for m in MODES[1:]
        },
        "max_interaction_fs": largest(lambda z: z["interaction_fs"]),
    }
    transfer = {}
    for k in SEARCH:
        selected = [v["search"][k] for v in values]
        transfer[k] = {
            "preparations": sum(z["preparations"] for z in selected),
            "distinct_maps": sum(z["distinct_map_bytes"] for z in selected),
            "attempts": sum(z["charged_routes"] for z in selected),
            "tied_left": sum(len(z["left_ties"]) > 1 for z in selected),
            "choice": dict(Counter(z["choice"] for z in selected)),
            **{
                s: {
                    **{
                        col: describe([z[s][col] for z in selected])
                        for col in ("saved_fs", "improvement", "excess_fs", "excess")
                    },
                    "improved": sum(z[s]["saved_fs"] > 0 for z in selected),
                    "worse": sum(z[s]["saved_fs"] < 0 for z in selected),
                    "unchanged": sum(z[s]["saved_fs"] == 0 for z in selected),
                }
                for s in SIDES
            },
        }
    return {
        "n": len(tasks),
        "paired": comparison,
        "strategies": strategies,
        "order": pairs,
        "variation": spreads,
        "transfer": transfer,
    }


def cohort(expected, qualified, corner):
    require(
        len(expected) == len(set(expected)) and len(expected) > 0, "ambiguous cohort"
    )
    valid = {k: qualified[k][corner] for k in expected if k in qualified}
    complete = len(valid) == len(expected)
    table = summary(valid)
    return {
        "expected": len(expected),
        "included": list(valid),
        "withheld": [k for k in expected if k not in valid],
        "cohort": table if complete else None,
        "complete_cases": None if complete else table,
        "lower_loss_prediction": (table["paired"]["mean"] < 0)
        if complete and corner == "tt" and len(expected) == 24
        else None,
    }
