"""Paired timing contrasts over selective layouts. No imputation of unrouted times."""

import argparse
import csv
from fractions import Fraction

from benchmark.product.sources import put

from ...accumulate import learn
from ...accumulate import score as shared
from ...program import canonical, need, sha
from .. import score as initial
from . import archive, layout, place, predict, queries

PILOT = "95f903fa63a8f4c754abfea658d31add32541bde"
PILOT_TASKS = "cab0579e4c03a0ccc480ec10e2e980481018720927c11faeceaa0cbaf4d0af75"
RULES = predict.RULES
BASE = "mapped"


def baseline():
    path = initial.E.RECORDS / "tasks.csv"
    need(sha(path) == PILOT_TASKS, "pilot outcomes changed")
    with path.open(newline="") as fh:
        data = list(csv.DictReader(fh))
    need(
        len(data) == len({r["task"] for r in data}) == 16
        and all(r["status"] == "complete" for r in data),
        "original comparison incomplete",
    )
    result = {}
    for r in data:
        row = {"task": r["task"], "state": "complete"}
        for key in (BASE, *RULES):
            row[key] = r[key]
            row[key + "_map_switch"] = int(r[key + "_changed_map"])
            row[key + "_reduction_fs"] = int(r[BASE + "_fs"]) - int(r[key + "_fs"])
            need(
                row[key + "_reduction_fs"] == int(r[key + "_reduction_fs"]),
                "prior loss",
            )
        result[r["task"]] = row
    return result


def eligible(difference, complete, unknown):
    """The eligible count can be any integer from C to C + U."""
    need(
        type(complete) is int and type(unknown) is int and min(complete, unknown) >= 0,
        "bad coverage count",
    )
    need(complete > 0 or difference == 0, "unobserved effect")
    if complete == 0:
        return {
            "possible_empty": True,
            "nonempty_range_fs": ["0", "0"] if unknown else None,
        }
    endpoints = sorted(
        [Fraction(difference, complete), Fraction(difference, complete + unknown)]
    )
    return {"possible_empty": False, "nonempty_range_fs": list(map(str, endpoints))}


def summarize(rows, rule):
    full = [r for r in rows if r["state"] == "complete"]
    skipped = [r for r in rows if r["state"] == "skipped"]
    failed = [r for r in rows if r["state"] == "disqualified"]
    need(
        len(full) + len(skipped) + len(failed) == len(rows)
        and all(r[rule] == r[BASE] and r[rule + "_reduction_fs"] == 0 for r in skipped),
        "uncovered change",
    )
    contributions = [r[rule + "_reduction_fs"] for r in full]
    total = sum(contributions)
    switches = sum(r[rule] != r[BASE] for r in rows)
    confirmed = len(full)
    unknown = len(skipped)
    # No all-eligible claim when a required menu has failed. The eligible
    # subpopulation still excludes known failed tasks by definition.
    return {
        "tasks": len(rows),
        "confirmed": confirmed,
        "unknown": unknown,
        "disqualified": [x["task"] for x in failed],
        "source_switches": switches,
        "map_switches": sum(r[rule + "_map_switch"] for r in rows),
        "confirmed_help": sum(t > 0 for t in contributions),
        "confirmed_equal": contributions.count(0),
        "confirmed_hurt": sum(t < 0 for t in contributions),
        "confirmed_sum_fs": total,
        "eligible_mean": eligible(total, confirmed, unknown),
        "all_eligible_sum_fs": None if failed else total,
        "all_eligible_mean_fs": None
        if failed or not rows
        else str(Fraction(total, len(rows))),
    }


def analyze(doc, screen, routed):
    required = set(doc["required"])
    all_jobs = {j for k in required for j in doc["cases"][k]["jobs"]}
    need(routed.keys() == all_jobs, "missing or extra source")
    tasks = []
    times = []
    sensitive = {}
    for name, case in sorted(doc["cases"].items()):
        requested = name in required
        table = (
            {j: shared.periods(routed[j]) for j in case["jobs"]} if requested else {}
        )
        issues = sorted(k for k, v in table.items() if v is None)
        loss = learn.loss(table) if requested and not issues else {}
        state = "disqualified" if issues else "complete" if requested else "skipped"
        for j in case["jobs"]:
            m = screen[j]
            need(m["map"] == case["maps"][j], "different pre-placement map")
            if requested:
                need(
                    routed[j]["source"] == m["source"] and routed[j]["map"] == m["map"],
                    "remap",
                )
            times.append(
                {
                    "task": name,
                    "job": j,
                    "state": state,
                    "source": m["source"],
                    "map": m["map"],
                    "mapped_fs": m["ideal"]["period_fs"],
                    "ticks": m["logic"]["ticks"],
                    "mapped_limit_violations": m["ideal"]["limit_violations"],
                    "issues": " ".join(routed[j]["issues"]) if requested else "",
                    **dict(zip(learn.COLUMNS, table.get(j) or [None] * 6, strict=True)),
                    "loss_fs": loss.get(j),
                }
            )
        row = {
            "task": name,
            "state": state,
            "invalid": " ".join(issues),
            "best_loss_fs": min(loss.values()) if loss else None,
        }
        base = case["votes"][BASE]["chosen"]
        for rule in (BASE, *RULES):
            job = case["votes"][rule]["chosen"]
            need(
                job in case["jobs"] and (requested or job == base), "unobserved switch"
            )
            row[rule] = job
            row[rule + "_loss_fs"] = loss.get(job)
            row[rule + "_map_switch"] = int(screen[job]["map"] != screen[base]["map"])
            row[rule + "_reduction_fs"] = (
                None if issues else loss[base] - loss[job] if requested else 0
            )
            if loss and rule != BASE and job != base:
                sensitive.setdefault(name, {})[rule] = initial.lifetime(
                    table, base, job
                )
        tasks.append(row)
    first = baseline()
    need(set(first).isdisjoint(doc["cases"]) and len(tasks) == 48, "wrong split")
    groups = {
        "initial": list(first.values()),
        "remaining": tasks,
        "pooled_tasks": [*first.values(), *tasks],
    }
    effects = {k: {r: summarize(t, r) for r in RULES} for k, t in groups.items()}
    primary = effects["remaining"]["agreement"]
    summary = {
        "schema": "sv-selective-contrast-1",
        "physical": False,
        "approved": False,
        "registration": doc["registration"],
        "original_outcomes": PILOT,
        "choices": place.REVISION,
        "source": layout.SOURCE,
        "archive_pins": layout.PINS,
        "required": doc["required"],
        "placements": len(routed) * 2,
        "unobserved_placements": (len(screen) - len(routed)) * 2,
        "possible": len(screen) * 2,
        "qualified_menus": [r["task"] for r in tasks if r["state"] == "complete"],
        "views": learn.COLUMNS,
        "rules": effects,
        "primary": "failed"
        if not primary["source_switches"]
        else "incomplete"
        if primary["disqualified"]
        else "lower"
        if primary["all_eligible_sum_fs"] > 0
        else "failed",
        "two_source_example": queries.example(),
        "worst_case_queries": queries.lower_bound(doc),
        "sensitivity_unit": "quarter fs",
        "remaining_sum_bounds": {},
    }
    if not any(x["state"] == "disqualified" for x in tasks):
        for rule in RULES:
            summary["remaining_sum_bounds"][rule] = {
                str(radius): [
                    sum(
                        group[rule]["endpoints"][str(radius)][s]
                        for group in sensitive.values()
                        if rule in group
                    )
                    for s in (0, 1)
                ]
                for radius in initial.BUDGETS
            }
    return summary, {
        "tasks.csv": shared.csv_data(tasks),
        "timing.csv": shared.csv_data(times),
        "sensitivity.json": canonical(sensitive),
        "summary.json": canonical(summary),
    }


def check(record=False):
    answer, files = analyze(*layout.read())
    for name, buf in files.items():
        dest = archive.DEST / name
        need(
            (record and not dest.exists()) or dest.read_bytes() == buf,
            "changed table " + name,
        )
    for name, buf in files.items():
        dest = archive.DEST / name
        if record and not dest.exists():
            put(dest, buf)
        need(dest.read_bytes() == buf, "readback " + name)
    return answer


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    summary = check(cli.parse_args().record)
    print("Decision", summary["primary"], "eligible", summary["qualified_menus"])
    print("Placements", summary["placements"], "of", summary["possible"])
    for k, v in summary["rules"].items():
        print(
            k,
            {
                r: [s["all_eligible_sum_fs"], s["eligible_mean"]["nonempty_range_fs"]]
                for r, s in v.items()
            },
        )
    print("Routed estimates only. Physical approval withheld.")
