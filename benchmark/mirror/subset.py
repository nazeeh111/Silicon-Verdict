"""Secondary complete-case and missing-period analysis. No outcome replacement."""

import argparse
from collections import Counter, defaultdict
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

import binding
import checker
import net_check
import partial
import predict
import programs as p
from programs import DATA, METHODS, encoded, require


def display(q):
    if q is None:
        return None
    with localcontext() as ctx:
        ctx.prec = 48
        return format(Decimal(q.numerator) / Decimal(q.denominator), ".9f")


def eligibility():
    values = defaultdict(lambda: defaultdict(list))
    rejected = []
    for pin in ("left", "right"):
        audit = net_check.read(pin)
        net_check.check(pin, audit)
        for r in binding.reduced(pin):
            t, m = r["task"], r["method"]
            view = r[pin]
            audit_row = audit["rows"][f"{t}_{m}"]
            if predict.qualifying(view) and not any(
                audit_row[k]
                for k in ("sta_exceptions", "different_pins", "disconnected")
            ):
                values[t][m].append(view["views"]["tt"]["period_fs"])
            else:
                rejected.append([t, m, pin])
    require(
        all(1 <= len(values[t][m]) <= 2 for t, m in p.JOBS), "no one-sided period floor"
    )
    return values, rejected


def orders(tasks, method):
    rows = [
        r
        for r in checker.rows("pairs")
        if r["task"] in tasks and (method == "all" or int(r[method]))
    ]
    require(
        len(rows) == len(tasks) * (15 if method == "all" else 1), "partial contrast set"
    )
    reports = {}
    for metric in ("ticks", "depth", "fpga", "lut", "ideal", "left_tt", "corrected_fs"):
        result = Counter()
        for r in rows:
            x, y = int(r[metric]), int(r["target_fs"])
            result["pairs"] += 1
            result["opposite"] += int(x * y < 0)
            result["tie"] += int(x * y == 0)
            result["strict_both"] += int(x * y != 0)
            result["opposite_all_views"] += int(
                x * y < 0
                and all(
                    x * int(r[s + "_" + v]) < 0
                    for s in ("left", "right")
                    for v in ("tt", "ff", "ss")
                )
            )
        reports[metric] = dict(result)
    return reports


def selection(cohort):
    choices = defaultdict(dict)
    for row in checker.rows("decisions"):
        key, t = row["rule"], row["task"]
        require(
            t in p.TASKS and t not in choices[key] and row["chosen"] in METHODS,
            "decision matrix",
        )
        choices[key][t] = row["chosen"]
    require(
        len(choices) == 13
        and all(u.keys() == p.TASKS.keys() for u in choices.values()),
        "partial rules",
    )
    rates = {}
    for name, choice in choices.items():
        regret = []
        for t, group in cohort.items():
            cost = {m: max(group[m]) for m in METHODS}
            optimum = min(cost.values())
            regret.append(Fraction(100 * (cost[choice[t]] - optimum), optimum))
        rates[name] = {
            "mean_pct": display(sum(regret) / len(regret)),
            "worst_pct": display(max(regret)),
            "best": regret.count(0),
        }
    return dict(choices), rates


def bounds(values, choices, ceiling):
    groups = {}
    for t, v in values.items():
        groups[t] = {
            m: (max(r), max(r) if len(r) == 2 else ceiling) for m, r in v.items()
        }
    contrasts = []
    pairs = [(k, None) for k in choices] + [
        ("learned", "baseline"),
        ("joint", "signed"),
        ("joint", "shared"),
    ]
    for a, b in pairs:
        frames = []
        for t, costs in groups.items():
            frames.append(
                partial.interval(
                    costs, choices[a][t], None if b is None else choices[b][t]
                )
            )
        contrasts.append(
            {
                "first": a,
                "second": b or "oracle",
                "mean_pp": [display(x) for x in partial.aggregate(frames)],
            }
        )
    return contrasts


def resource(tasks):
    certs = checker.doc("certificates")
    rows = {t: certs[t] for t in tasks}
    cams = checker.doc("adaptive")["groups"]
    trials = checker.doc("attempt")["groups"]
    require(cams == trials, "different repeated calls")
    for t, rec in rows.items():
        require(
            rec["task_status"] == "qualified_model" and not cams[t]["unavailable"],
            "rejected call",
        )
        for policy in ("baseline", "learned"):
            require(
                rec["priority"][policy][-1] == cams[t][policy],
                "different completed trace",
            )
    minima = [v["complete"]["minimum"] for v in rows.values()]
    return {
        "groups": len(rows),
        "all_right": 6 * len(rows),
        "exact_minimum": sum(minima),
        "lower_bound": sum(v["complete"]["lower_bound"] for v in rows.values()),
        "minimum_histogram": {str(k): v for k, v in Counter(minima).items()},
        "robust_when_all_seen": sum(
            v["complete"]["strict_minimum"] is not None for v in rows.values()
        ),
        "union_executed": sum(len(cams[t]["executed"]) for t in rows),
        "priorities": {
            policy: {
                "calls": sum(len(cams[t][policy]["completed"]) for t in rows),
                "robust_at_stop": sum(
                    cams[t][policy]["certificate"]["robust_unique"] for t in rows
                ),
                "minimum_attained": sum(
                    len(cams[t][policy]["completed"]) == v["complete"]["minimum"]
                    for t, v in rows.items()
                ),
            }
            for policy in ("baseline", "learned")
        },
    }


def analyze():
    values, rejected = eligibility()
    complete = {t: g for t, g in values.items() if all(len(r) == 2 for r in g.values())}
    require(
        complete and len(complete) + len({k[0] for k in rejected}) == len(p.TASKS),
        "qualification partition",
    )
    choices, rates = selection(complete)
    return {
        "schema": "mirror-missing-1",
        "evidence": "secondary_asic_model",
        "device_tested": False,
        "manufacture": False,
        "protocol": p.hashfile(p.BASE / "incomplete/sensitivity.md"),
        "anchor": p.hashfile(DATA / "scores.json"),
        "total_groups": len(values),
        "excluded_readings": rejected,
        "complete": list(complete),
        "complete_case": {
            "eligibility": "every placement passes every electrical and network check",
            "rules": rates,
            "resources": resource(complete),
            "orders": {
                k: orders(complete, k) for k in ("all", "reference", "challenge")
            },
        },
        "all_groups": {
            "null_endpoint": "infinite in that direction",
            "no_ceiling": bounds(values, choices, None),
            "conditional_20ns": bounds(values, choices, 20_000_000),
        },
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    item = analyze()
    report = encoded(item)
    if args.out:
        with args.out.open("xb") as stream:
            stream.write(report)
    else:
        require(
            report == (DATA / "sensitivity.json").read_bytes(),
            "secondary results drift",
        )
    print("Secondary complete cases", len(item["complete"]), "of", item["total_groups"])
    print(item["complete_case"]["resources"])
    print(item["all_groups"]["no_ceiling"][-3:])
