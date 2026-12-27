"""Evaluate candidate decisions on whole tables of held-out residuals.

All inputs are integer femtoseconds. A table has one row per source and one
column per common condition. Scenarios are deterministic sensitivity cases.
"""

import hashlib
from itertools import combinations

from ...accumulate.learn import loss
from ...program import need

METHODS = (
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
)
ORDERS = ("reference", "margin", "simulation", "scenarios")
SELECTORS = (
    "mapped",
    "scenarios",
    "tail",
    "average",
    "controls",
    "alphabetical",
    "parent",
    "area",
    "ticks",
    "direct",
    "arithmetic",
    "filter",
    "pooled",
    "agreement",
)


def table(rows, names):
    need(
        set(rows) == set(names)
        and len(names) == len(rows) > 0
        and all(
            len(values) == 6 and all(type(z) is int for z in values)
            for values in rows.values()
        ),
        "incomplete or non-integral period table",
    )


def rank(scores, order):
    best = min(scores.values())
    ties = [j for j in order if scores[j] == best]
    return {"chosen": ties[0], "ties": ties}


def adjusted(values, fitted):
    """Subtract one out-of-fold prediction from its entire parent table."""
    table(values, METHODS)
    table(fitted, METHODS)
    return {
        j: tuple(x - y for x, y in zip(values[j], fitted[j], strict=True))
        for j in METHODS
    }


def transfer(target, residuals, maps):
    table(target, METHODS)
    need(set(maps) == set(METHODS), "missing map")
    first = {}
    alias = {j: first.setdefault(maps[j], j) for j in METHODS}
    for residual in residuals:
        table(residual, METHODS)
        samples = {
            i: tuple(x + y for x, y in zip(target[i], residual[i], strict=True))
            for i in first.values()
        }
        yield {j: samples[i] for j, i in alias.items()}


def evaluate(cases, tail=8):
    """Return three decision criteria. Avoid rounding intermediate means."""
    need(0 < tail <= len(cases), "invalid tail size")
    for case in cases:
        table(case, METHODS)
    observed = [loss(x) for x in cases]
    totals = {
        j: tuple(map(sum, zip(*(x[j] for x in cases), strict=True))) for j in METHODS
    }
    costs = {
        "scenarios": {j: sum(s[j] for s in observed) for j in METHODS},
        "tail": {
            j: sum(sorted((s[j] for s in observed), reverse=True)[:tail])
            for j in METHODS
        },
        "average": loss(totals),
    }
    return costs, {k: rank(v, METHODS) for k, v in costs.items()}


def trials(task, mapped, ticks, cases):
    """All 45 pairs, with overlapping fixed-budget samples marked in place."""
    rows = []
    for i, j in combinations(METHODS, 2):
        key = f"consensus-v1|{task}|{i}|{j}".encode("ascii")
        delta = mapped[i] - mapped[j]
        count = sum(delta * (max(s[i][:2]) - max(s[j][:2])) < 0 for s in cases)
        rows.append(
            {
                "task": task,
                "first": i,
                "second": j,
                "margin_fs": abs(delta),
                "digest": hashlib.sha256(key).hexdigest(),
                "opposed": int(delta * (ticks[i] - ticks[j]) < 0),
                "predicted_reversals": count,
            }
        )
    valid = [r for r in rows if r["margin_fs"] > 0]
    need(len(valid) >= 3, "insufficient strict pairs")
    # Stable sorting uses the original menu indices after a digest collision.
    keys = {
        "reference": lambda r: (),
        "margin": lambda r: (r["margin_fs"],),
        "simulation": lambda r: (-r["opposed"],),
        "scenarios": lambda r: (-r["predicted_reversals"], r["margin_fs"]),
    }
    for mode in ORDERS:
        positions = sorted(valid, key=lambda r: (*keys[mode](r), r["digest"]))[:3]
        for r in rows:
            r[mode] = positions.index(r) + 1 if r in positions else 0
    return rows
