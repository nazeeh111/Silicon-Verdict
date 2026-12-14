"""Score the frozen timing census. Missing replies stay in the test denominator."""

import csv
import io
from argparse import ArgumentParser
from collections import Counter
from itertools import product
from statistics import mean, median

from asic.deployment import panel
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import fit, forecast, inputs, obtain

CLEARANCE_FS = 50000
REPORT = obtain.ROOT / "scores.json"
TABLE = obtain.ROOT / "orders.csv"


def observations(receipt, task):
    cells = []
    control = []
    for s, c in product(panel.SIDES, CORNERS):
        v = [receipt["observations"][s][c][k] for k in task["paths"][s]]
        if any(t["status"] != "exact" for t in v):
            return None
        cells.append([t["fs"] for t in v])
        control.append(receipt["controls_fs"][s][c])
    return conditional_result(cells, control)


def conditional_result(groups, limits):
    """Original conditional STA responses only. Six conditions by four paths."""
    require(
        len(groups) == len(limits) == 6 and all(len(row) == 4 for row in groups),
        "condition shape",
    )
    require(
        all(type(x) is int and x > 0 for row in groups for x in row), "invalid period"
    )
    differences = [v[i + 2] - v[i] for v in groups for i in (0, 1)]
    headroom = min(min(v) - q for v, q in zip(groups, limits, strict=True))
    margins = [min(headroom, min(differences)), min(headroom, -max(differences))]
    order = 0 if min(differences) > 0 else 1 if max(differences) < 0 else None
    return {
        "margin": margins,
        "winner": order,
        "headroom": headroom,
        "signed": differences,
        "best": max(margins),
        "possible": max(margins) > CLEARANCE_FS,
    }


def outcome(pred, y):
    ref = {
        "forecast": pred["winner"],
        "score_fs": pred["score"],
        "screen": pred["score"] > CLEARANCE_FS,
    }
    if y is None:
        return {
            **ref,
            "status": "unresolved",
            "lead_fs": None,
            "margin_fs": None,
            "error_fs": None,
            "clear": None,
            "possible": None,
            "regret_fs": None,
        }
    w = pred["winner"]
    sign = 1 - 2 * w
    observed = y["margin"][w]
    advantage = [sign * g for g in y["signed"]]
    return {
        **ref,
        "status": "mixed"
        if y["winner"] is None
        else "agreement"
        if y["winner"] == w
        else "reversal",
        "lead_fs": min(advantage),
        "margin_fs": observed,
        "error_fs": pred["score"] - observed,
        "clear": observed > CLEARANCE_FS,
        "possible": y["possible"],
        "regret_fs": [max(0, -v) for v in advantage],
    }


def count(rows):
    freq = Counter(r["status"] for r in rows)
    n = len(rows)
    exact = [r for r in rows if r["status"] != "unresolved"]
    strict = freq["agreement"] + freq["reversal"]
    errors = [r["error_fs"] for r in exact]
    regret = [v for r in exact for v in r["regret_fs"]]

    def average(data):
        return mean(data) if data else None

    return {
        "n": n,
        "resolved": len(exact),
        "strict": strict,
        "orders": dict(freq),
        "reversal_fraction_strict": freq["reversal"] / strict if strict else None,
        "possible": sum(r["possible"] for r in exact),
        "predicted_passes": sum(r["screen"] for r in rows),
        "actual_passes": sum(r["clear"] for r in exact),
        "joint_passes": sum(r["screen"] and r["clear"] for r in exact),
        "false_positives": sum(r["screen"] and not r["clear"] for r in exact),
        "missed_correct_orientation": sum(
            r["clear"] and not r["screen"] for r in exact
        ),
        "missed_either_orientation": sum(
            r["possible"] and not (r["clear"] and r["screen"]) for r in exact
        ),
        "mae_margin_fs": average([abs(v) for v in errors]),
        "maximum_error_fs": max(map(abs, errors), default=None),
        "median_absolute_error_fs": median(map(abs, errors)) if errors else None,
        "signed_error_fs": average(errors),
        "local_pairs": len(regret),
        "period_excess_fs": average(regret),
        "worst_excess_fs": max(regret, default=None),
    }


def budget(keys, choices, truth, computed):
    require(
        len(keys) == len(set(keys)) and set(keys) <= set(choices),
        "non-unique selected query",
    )
    rows = [computed[k] for k in keys]
    known = [truth[k] for k in choices if truth[k] is not None]
    best = max((y["best"] for y in known), default=None)
    found = max(
        (r["margin_fs"] for r in rows if r["margin_fs"] is not None), default=None
    )
    feasible = sum(y["possible"] for y in known)
    unknown = len(choices) - len(known)
    passes = sum(r["clear"] is True for r in rows)
    missing = sum(r["clear"] is None for r in rows)
    return {
        "targets": keys,
        "tally": count(rows),
        "passes_bounds": [passes, passes + missing],
        "attainable_bounds": [
            min(len(keys), v) for v in (feasible, feasible + unknown)
        ],
        "best_resolved_margin_fs": found,
        "oracle_resolved_margin_fs": best,
        "loss_fs": best - found
        if best is not None and found is not None and not unknown
        else None,
    }


def partition(rows, truth, shortlists):
    by_method = {}
    for policy in forecast.POLICIES:
        name = "midpoint" if policy == "draw" else policy
        answer = {k: outcome(v["estimates"][name], truth[k]) for k, v in rows.items()}
        demand = shortlists[policy]
        require(demand == forecast.select(rows, policy), "wrong decision list")
        by_method[policy] = {
            "population": count(list(answer.values())),
            "budgets": {
                str(n): budget(demand[:n], rows, truth, answer)
                for n in forecast.BUDGETS
            },
        }
    return by_method


def paired(summary):
    changes = {}
    pooled = 0
    interval = [0, 0]
    for arm in panel.ARMS:
        policies = summary["new"][arm]["policies"]
        x, y = (policies[p]["budgets"]["8"] for p in ("corrected", "midpoint"))
        require(len(x["targets"]) == len(y["targets"]), "unmatched budget")
        a, b = x["passes_bounds"], y["passes_bounds"]
        difference = a[0] - b[0]
        pooled += difference
        baseline = set(y["targets"])
        unknown = set()
        for case in (x, y):
            if case["tally"]["resolved"] < case["tally"]["n"]:
                unknown.update(case["targets"])
        lower, upper = a[0] - b[1], a[1] - b[0]
        interval[0] += lower
        interval[1] += upper
        changes[arm] = {
            "denominator": len(x["targets"]),
            "corrected": a,
            "midpoint": b,
            "overlap": len(set(x["targets"]) & baseline),
            "difference_bounds": [lower, upper],
            "different_stimuli": len(set(x["targets"]) - baseline),
            "complete": not unknown,
        }
    return {
        "filters": changes,
        "difference_bounds": interval,
        "difference_of_verified_counts": pooled,
    }


def details(rows, truth):
    fp = io.StringIO()
    w = csv.writer(fp, lineterminator="\n")
    w.writerow(
        (
            "request",
            "arm",
            "set",
            "packed_word",
            "bit",
            "class",
            "pilot_calls",
            "policy",
            "forecast",
            "score_fs",
            "order",
            "lead_fs",
            "control_headroom_fs",
            "margin_fs",
            "possible",
            "passes",
            "joint",
            "regret_fs_12_local_pairs",
        )
    )
    for k, r in sorted(rows.items()):
        value = truth[k]
        for method in fit.POLICIES:
            q = outcome(r["estimates"][method], value)
            w.writerow(
                [
                    k,
                    r["arm"],
                    r["set"],
                    r["word"],
                    r["bit"],
                    r["group"],
                    r["pilot_matches"],
                    method,
                    q["forecast"],
                    q["score_fs"],
                    q["status"],
                    q["lead_fs"],
                    value and value["headroom"],
                    q["margin_fs"],
                    q["possible"],
                    q["clear"],
                    q["clear"] and q["screen"],
                    " ".join(map(str, q["regret_fs"] or [])),
                ]
            )
    return fp.getvalue().encode()


def analyze(receipt):
    locked = forecast.read()
    src = inputs.read()
    require(
        receipt["registration"] == forecast.PIN
        and receipt["paths"] == inputs.PIN
        and receipt["physical"] is receipt["approved"] is False,
        "wrong condition set",
    )
    blocked = bool(receipt["controls"]["flags"])
    truth = {
        k: observations({**receipt, "controls_fs": src["controls"]}, t)
        for k, t in src["tasks"].items()
    }
    rows = locked["rows"]
    summary = {}
    for group in forecast.GROUPS:
        entry = {}
        for arm in panel.ARMS:
            targets = {
                k: r for k, r in rows.items() if r["arm"] == arm and r["set"] == group
            }
            plan = locked["summary"]["groups"][group][arm]
            entry[arm] = {
                "n": len(targets),
                "classes": plan["classes"],
                "words": plan["words"],
                "policies": partition(targets, truth, plan["shortlists"]),
            }
        summary[group] = entry
    csv_bytes = details(rows, truth)
    return {
        "schema": "sv-timing-census-scores-1",
        "evidence": "conditional_static_timing",
        "physical": False,
        "approved": False,
        "registration": forecast.PIN,
        "timing": obtain.PIN,
        "orders": digest(csv_bytes),
        "groups": summary,
        "withheld": blocked,
        "controls": receipt["controls"],
        "primary": None if blocked else paired(summary),
    }, csv_bytes


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    report, table = analyze(obtain.read())
    for target, blob in ((REPORT, formatted(report)), (TABLE, table)):
        if args.record:
            with target.open("xb") as out:
                out.write(blob)
        require(target.read_bytes() == blob, "score mismatch")
    print("Withheld", report["withheld"], "primary", report["primary"])
