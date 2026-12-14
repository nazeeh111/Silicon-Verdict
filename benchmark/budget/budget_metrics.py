"""Fixed two-map strategies and whole-function sensitivity analysis."""

import math
import random
from collections import Counter
from fractions import Fraction
from statistics import mean

import control
import judgment
from generate import r, require

POLICIES = ("conventional", *control.SECONDARY)
PAIRS = (
    ("pair_learned", "pair_conventional"),
    ("learned", "analytic"),
    ("learned", "signed"),
    ("learned", "mapped_fs"),
)


def pick(panel, keys):
    return min(keys, key=lambda k: panel[k]["mapped_fs"]) if keys else None


def question(task, panel, partners, forecast):
    labels = judgment.winners(panel)
    require(
        set(partners) == set(POLICIES)
        and set(forecast) == set(POLICIES) | {"five"}
        and set(panel) == set(r.METHODS),
        "policy roster",
    )
    labels["five"] = pick(panel, control.CONTROLS)
    require(
        labels["five"] == forecast["five"]["pick"]
        and forecast["five"]["candidates"] == list(control.CONTROLS)
        and forecast["five"]["periods_fs"]
        == [panel[k]["mapped_fs"] for k in control.CONTROLS],
        "different conventional decision",
    )
    paired = {}
    for key in POLICIES:
        alternative = partners[key]
        second = alternative["second"]
        first = "signed"
        pool = [first, second]
        winner = pick(panel, pool)
        a, b = panel[first], panel[second]
        require(
            a["rtl"] != b["rtl"]
            and forecast[key]
            == {
                "pick": winner,
                "candidates": pool,
                "fallback": alternative["fallback"],
                "periods_fs": [a["mapped_fs"], b["mapped_fs"]],
            },
            "unmatched prediction",
        )
        labels["pair_" + key] = winner
        allowed = [m for m in pool if panel[m]["mapped_limits"] == 0]
        clear = pick(panel, allowed)
        base = panel[partners["conventional"]["second"]]
        paired[key] = {
            **alternative,
            "distinct_from_conventional": b["rtl"] != base["rtl"],
            "different_map_from_conventional": b["mapped"] != base["mapped"],
            "same_map_as_signed": a["mapped"] == b["mapped"],
            "ideal_tie": a["mapped_fs"] == b["mapped_fs"],
            "decision": winner,
            "displaced_signed": winner != first,
            "cleared_decision": clear,
            "clear_observed_fs": panel[clear]["target"] if clear else None,
            "order": judgment.pair(
                a["mapped_fs"], b["mapped_fs"], a["target"], b["target"]
            ),
        }
    info = judgment.single(panel, labels)
    values = {}
    for name, label in labels.items():
        cost = info["observed"][name]
        reg = info["regret"][name]
        values[name] = {
            "selected": label,
            "rtl": panel[label]["rtl"],
            "target_fs": cost,
            "regret_pct": float(reg) if reg is not None else None,
            "excess_fs": cost - info["best_available_fs"] if info["complete"] else None,
            "lower_bound_pct": float(info["floor"][name]),
            "ideal_violations": panel[label]["mapped_limits"],
        }
    return {
        "task": task,
        "complete": info["complete"],
        "best_fs": info["best_available_fs"],
        "decisions": values,
        "partners": paired,
        "distinct_sources": len({v["rtl"] for v in panel.values()}),
        "ideal_flags": sum(v["mapped_limits"] > 0 for v in panel.values()),
    }


def contrast(items, a, b):
    changes = {}
    raw = []
    for record in items:
        first, second = [record["decisions"][k] for k in (a, b)]
        x, y = first["target_fs"], second["target_fs"]
        if None not in (x, y):
            raw.append(x - y)
            if record["complete"]:
                changes[record["task"]] = 100 * Fraction(x - y, record["best_fs"])
    vals = list(changes.values())
    info = {
        "first": a,
        "second": b,
        "tasks": len(items),
        "usable": len(vals),
        "paired": len(raw),
        "absent": len(items) - len(raw),
        "wins": sum(t < 0 for t in raw),
        "ties": raw.count(0),
        "losses": sum(t > 0 for t in raw),
        "paired_mean_delta_fs": mean(raw) if raw else None,
        "full_mean_delta_pp": float(mean(vals))
        if vals and len(vals) == len(items)
        else None,
    }
    if not vals:
        return info
    hi = max(changes, key=changes.get)
    n = len(vals)
    v = list(map(float, vals))
    rng = random.Random(77017)
    series = sorted(
        math.fsum(v[rng.randrange(n)] for _ in range(n)) / n for _ in range(10000)
    )
    drop = [float((sum(vals) - x) / (n - 1)) for x in vals] if n > 1 else None
    info["complete_cases"] = {
        "mean_delta_pp": float(mean(vals)),
        "paired_percentile_95": [series[249], series[9749]],
        "leave_one_out": [min(drop), max(drop)] if drop else None,
        "largest_delta_pp": float(changes[hi]),
        "largest_delta_task": hi,
        "values_pp": {k: float(x) for k, x in changes.items()},
    }
    return info


def summaries(items):
    eligible = [q for q in items if q["complete"]]

    def summarize(label):
        rows = [v["decisions"][label] for v in eligible]
        regret = [row["regret_pct"] for row in rows]
        period = [row["excess_fs"] for row in rows]
        return {
            "n": len(items),
            "usable": len(eligible),
            "mean_regret_pct": mean(regret)
            if regret and len(rows) == len(items)
            else None,
            "mean_lower_bound_pct": mean(
                q["decisions"][label]["lower_bound_pct"] for q in items
            ),
            "ideal_flags": sum(
                q["decisions"][label]["ideal_violations"] > 0 for q in items
            ),
            "complete_cases": {
                "mean_pct": mean(regret) if regret else None,
                "max_pct": max(regret, default=None),
                "mean_excess_fs": mean(period) if period else None,
                "max_excess_fs": max(period, default=None),
                "best": regret.count(0),
            },
        }

    policies = {k: summarize(k) for k in items[0]["decisions"]}
    for tag in POLICIES:
        label = "pair_" + tag
        row = policies[label]
        for which in (
            "fallback",
            "displaced_signed",
            "distinct_from_conventional",
            "different_map_from_conventional",
            "same_map_as_signed",
            "ideal_tie",
        ):
            row[which] = sum(q["partners"][tag][which] for q in items)
        row["orders"] = dict(Counter(q["partners"][tag]["order"] for q in items))
        row["seconds"] = dict(Counter(q["partners"][tag]["second"] for q in items))
        row["issued"] = len(items)
        for field in ("displaced_signed", "distinct_from_conventional"):
            changed = [
                q["decisions"][label]["regret_pct"]
                for q in eligible
                if q["partners"][tag][field]
            ]
            row["when_" + field] = {
                "n": len(changed),
                "mean_regret_pct": mean(changed) if changed else None,
            }
        alt = [
            100
            * Fraction(
                q["partners"][tag]["clear_observed_fs"] - q["best_fs"], q["best_fs"]
            )
            for q in eligible
            if q["partners"][tag]["clear_observed_fs"] is not None
        ]
        row["clear_only"] = {
            "abstain": sum(
                q["partners"][tag]["cleared_decision"] is None for q in items
            ),
            "usable": len(alt),
            "mean_conditional_regret_pct": float(mean(alt)) if alt else None,
        }
    return policies


def evaluate(tasks, panels, allocation, predictions):
    require(
        len(tasks) == len(set(tasks))
        and len(tasks) > 0
        and set(tasks) == set(panels) == set(allocation) == set(predictions),
        "task population",
    )
    items = [question(t, panels[t], allocation[t], predictions[t]) for t in tasks]
    return {
        "n": len(items),
        "complete": sum(v["complete"] for v in items),
        "eligibility": "both_orientations_qualified",
        "ideal_and_routed_clear": sum(
            v["complete"] and not v["ideal_flags"] for v in items
        ),
        "unique_sources": sum(v["distinct_sources"] for v in items),
        "ideal_disqualified": sum(v["ideal_flags"] for v in items),
        "policies": summaries(items),
        "contrasts": {a + "_vs_" + b: contrast(items, a, b) for a, b in PAIRS},
        "comparisons": judgment.reversals(list(panels.values())),
        "tasks": items,
    }
