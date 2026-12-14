"""Sampling before routing, finite-table comparisons and loss bounds."""

from collections import Counter
from fractions import Fraction
from itertools import combinations

from .sources import GROUPS, LABELS, need, sha

PREDICT = ("ticks", "route_ps", "mapped_fs")
VIEWS = ("tt", "ff", "ss")
SIDES = ("left", "right")
PAIRS = tuple(combinations(LABELS, 2))
CLASS = (
    "agreement",
    "reversal",
    "predicted_tie",
    "observed_tie",
    "double_tie",
    "missing",
)


def order(a, b):
    return None if a is None or b is None else (a > b) - (a < b)


def classify(pred, obs):
    if pred is None or obs is None:
        return "missing"
    if pred == obs == 0:
        return "double_tie"
    if not pred:
        return "predicted_tie"
    if not obs:
        return "observed_tie"
    return "agreement" if pred == obs else "reversal"


def key(pair):
    return sha(("product|" + "|".join(pair)).encode("ascii"))


def priority(pair, pred):
    a, b = pair
    ratios = [Fraction(pred[a][k], pred[b][k]) for k in PREDICT]
    low, high = min(ratios), max(ratios)
    return (low < 1 < high, high / low)


def freeze(pred):
    need(
        set(pred) == set(LABELS)
        and len(PAIRS) == 231
        and all(
            type(row[k]) is int and row[k] > 0 for row in pred.values() for k in PREDICT
        ),
        "not all products have verified forecasts",
    )
    ordinary = sorted(PAIRS, key=key)
    ranks = {ab: priority(ab, pred) for ab in PAIRS}
    stress = sorted(
        ordinary[16:], key=lambda p: (-int(ranks[p][0]), -ranks[p][1], key(p))
    )
    groups = {
        k: min(forms, key=lambda m: (pred[m]["mapped_fs"], m))
        for k, forms in GROUPS.items()
    }
    cases = []
    for pair in ordinary:
        opposite, ratio = ranks[pair]
        cases.append(
            {
                "a": pair[0],
                "b": pair[1],
                "hash": key(pair),
                "strict": opposite,
                "span": [ratio.numerator, ratio.denominator],
                "sample": "reference"
                if pair in ordinary[:16]
                else "stress"
                if pair in stress[:16]
                else "other",
            }
        )
    need(len({c["hash"] for c in cases}) == 231, "hash collision")
    return {
        "schema": "sv-products-before-layout-1",
        "forecasts": pred,
        "choices": groups,
        "pairs": cases,
        "physical": False,
        "approved": False,
    }


def choose(labels, forecasts, outcome, policy):
    method = min(labels, key=lambda m: (forecasts[m][policy], m))
    known = {k: outcome[k] for k in labels if outcome[k] is not None}
    best = min(known, key=lambda k: (known[k], k)) if known else None
    period = outcome[method]
    complete = len(known) == len(labels)
    cost = (
        Fraction(100 * (period - known[best]), known[best])
        if period is not None
        else Fraction()
    )
    return {
        "choice": method,
        "target_fs": period,
        "best_known": best,
        "best_known_fs": known.get(best),
        "complete": complete,
        "candidates": len(labels),
        "eligible": len(known),
        "regret_pct": float(cost) if complete else None,
        "lower_bound_pct": float(cost),
        "excess_fs": period - known[best] if complete else None,
    }


def compare_pair(record, forecast, table):
    a, b = record["a"], record["b"]

    def path(x):
        return order(x[a], x[b])

    before = {k: order(forecast[a][k], forecast[b][k]) for k in PREDICT}
    seen = {k: path(v) for k, v in table.items()}
    differences = {
        k: None if seen[k] is None else records[a] - records[b]
        for k, records in table.items()
    }
    checks = [differences[side + "_" + v] for side in SIDES for v in VIEWS]
    complete = None not in checks
    stable = complete and (max(checks) < 0 or min(checks) > 0)
    margin = min(abs(z) for z in checks) if complete else None
    return {
        "a": a,
        "b": b,
        "sample": record["sample"],
        "prior": before,
        "sign": seen,
        "differences_fs": differences,
        "stable": stable if complete else None,
        "worst_gap_fs": margin,
        "stable_25ps": (stable and margin > 50000) if complete else None,
    }


def tally(records, source, dest):
    classes = Counter()

    def value(row, k):
        return row["prior"][k] if k in PREDICT else row["sign"][k]

    for row in records:
        classes[classify(value(row, source), value(row, dest))] += 1
    strict = classes["agreement"] + classes["reversal"]
    return {
        "counts": {k: classes[k] for k in CLASS},
        "strict": strict,
        "total": len(records),
        "reversed_fraction_strict": classes["reversal"] / strict if strict else None,
    }


def report(lock, outcomes):
    pred = lock["forecasts"]
    need(
        freeze(pred) == lock and set(outcomes) == set(LABELS),
        "different forecast or scope",
    )
    table = {
        s + "_" + c: {m: outcomes[m][s][c] for m in LABELS}
        for s in SIDES
        for c in VIEWS
    }
    need(
        all(
            x is None or type(x) is int and x > 0
            for col in table.values()
            for x in col.values()
        ),
        "period values",
    )
    for c in VIEWS:
        combined = {}
        for m in LABELS:
            v = [table[s + "_" + c][m] for s in SIDES]
            combined[m] = max(v) if None not in v else None
        table["worse_" + c] = combined
    pairs = [compare_pair(r, pred, table) for r in lock["pairs"]]
    counts = {}
    for sample in ["reference", "stress", "all"]:
        rows = pairs if sample == "all" else [p for p in pairs if p["sample"] == sample]
        need(len(rows) == (231 if sample == "all" else 16), "sampling")
        counts[sample] = {
            "robust": sum(p["stable_25ps"] is True for p in rows),
            "stable": sum(p["stable"] is True for p in rows),
            "unresolved": sum(p["stable"] is None for p in rows),
            "n": len(rows),
        }
        for s, t in (
            *combinations(PREDICT, 2),
            *((x, "worse_tt") for x in PREDICT),
            ("left_tt", "right_tt"),
            ("worse_ff", "worse_ss"),
        ):
            counts[sample][s + "_to_" + t] = tally(rows, s, t)
    menus = {
        **GROUPS,
        "complete_table": LABELS,
        "selected": tuple(lock["choices"].values()),
    }
    choices = {
        k: {p: choose(forms, pred, table["worse_tt"], p) for p in PREDICT}
        for k, forms in menus.items()
    }
    return {
        "schema": "sv-product-placements-1",
        "counts": counts,
        "choices": choices,
        "ordered_pairs": pairs,
        "times_fs": table,
        "physical": False,
        "approved": False,
    }
