"""Post hoc sensitivity of the published SV4 ratio forecasts. No refitting."""

import argparse
import json
from decimal import Decimal as D
from decimal import localcontext
from itertools import combinations

from audit import DATA, METHODS, VIEWS, check, evidence, panel, read

TARGET = DATA.parent / "diagnostics.json"


def average(items):
    return sum(items) / len(items)


def fixed(value):
    return format(value, ".12f")


def log_errors(pre, corrected, actual):
    check(all(x > 0 for x in (pre, corrected, actual)), "nonpositive ratio")
    return ((pre / actual).ln(), (corrected / actual).ln())


def assess(table, frozen, view):
    errors, deltas = [], []
    tasks = {}
    for t, group in table.items():
        control = group["signed"]
        values = {m: D(group[m][view]) / control[view] for m in METHODS}
        before = {m: D(group[m]["ideal"]) / control["ideal"] for m in METHODS}
        after = {m: D(frozen[t]["ratios"][m]) for m in METHODS}
        check(after["signed"] == 1, "reference forecast")
        for rule, ratios in (("ideal", before), ("residual", after)):
            check(
                min(METHODS, key=ratios.get) == frozen[t]["choices"][rule],
                "unlocked decision",
            )
        records = {}
        local = []
        for m in METHODS:
            if m == "signed":
                continue
            pair = log_errors(before[m], after[m], values[m])
            local.append(pair)
            records[m] = {
                "pre": fixed(before[m]),
                "corrected": fixed(after[m]),
                "actual": fixed(values[m]),
                "pre_log_error": fixed(pair[0]),
                "corrected_log_error": fixed(pair[1]),
            }
        errors.extend(local)
        delta = average([abs(b) - abs(a) for a, b in local])
        deltas.append(delta)
        changed = [
            [a, b]
            for a, b in combinations(METHODS, 2)
            if (before[a] - before[b]) * (after[a] - after[b]) < 0
        ]
        tasks[t] = {
            "delta_mae": fixed(delta),
            "changed_strict_orders": changed,
            "ratios": records,
        }
    check(len(errors) == 36 and len(tasks) == 12, "diagnostic population")
    estimates = {}
    for idx, label in enumerate(("pre", "corrected")):
        v = [pair[idx] for pair in errors]
        estimates[label] = {
            "mae": fixed(average(list(map(abs, v)))),
            "rmse": fixed(average([x * x for x in v]).sqrt()),
        }
    # All decisions are on whole tasks. Exhaust every deletion of one task.
    loo = [(sum(deltas) - d) / 11 for d in deltas]
    summary = {
        "errors": estimates,
        "ratios_closer": sum(abs(b) < abs(a) for a, b in errors),
        "tasks_closer": sum(x < 0 for x in deltas),
        "leave_one_out_delta_mae": [fixed(min(loo)), fixed(max(loo))],
        "strict_order_changes": sum(
            len(r["changed_strict_orders"]) for r in tasks.values()
        ),
    }
    if view == "routed":
        return {"summary": summary, "tasks": tasks}
    return {
        "summary": summary,
        "task_delta_mae": {k: r["delta_mae"] for k, r in tasks.items()},
    }


def build():
    report = evidence()
    frozen, table = read("lock.json")["test"], panel()
    with localcontext() as ctx:
        ctx.prec = 50
        results = {key: assess(table, frozen, key) for key in ["routed", *VIEWS]}
    return {
        "analysis": "exploratory_after_scoring",
        "device_tested": False,
        "refitted": False,
        "evidence": report["evidence"],
        "forecast_sha256": report["forecast_sha256"],
        "evaluation_sha256": report["evaluation_sha256"],
        "views": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    result = build()
    blob = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    if parser.parse_args().record:
        with TARGET.open("xb") as handle:
            handle.write(blob)
    check(TARGET.read_bytes() == blob, "diagnostic drift")
    for name, view in result["views"].items():
        print(name, view["summary"])
