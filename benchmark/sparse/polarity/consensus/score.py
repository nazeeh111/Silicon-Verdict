"""Quantify the new result and revisit the earlier conditional totals without rewriting them."""

import argparse
import csv
import json
from fractions import Fraction
from itertools import combinations

from benchmark.product.sources import put

from ...accumulate import learn
from ...accumulate.score import csv_data, periods
from ...program import canonical, need, sha
from .. import score as pilot
from ..bounds import cases
from . import admit, predict
from .decision import METHODS, ORDERS, SELECTORS


def evaluate(task, case, screen, runs):
    """Keep timing evidence for the available circuits of an ineligible menu."""
    ballots = case["votes"]
    menu = case["jobs"]
    missing = [j for j in menu if j not in runs]
    times = {j: periods(runs[j]) for j in menu if j in runs}
    invalid = [k for k, v in times.items() if v is None]
    losses = learn.loss(times) if not missing and not invalid else {}
    first, rows = {}, []
    for job in menu:
        method = job.split("-")[1]
        source = screen[job]
        need(case["maps"][method] == source["map"], "map identity")
        if job in runs:
            need(
                all(runs[job][k] == source[k] for k in ("map", "source")),
                "changed implementation",
            )
        rows.append(
            {
                "task": task,
                "job": job,
                "map": source["map"],
                "source": source["source"],
                "first": first.setdefault(source["map"], job),
                "mapped_fs": source["ideal"]["period_fs"],
                "mapped_limit_violations": source["ideal"]["limit_violations"],
                "ticks": source["logic"]["ticks"],
                "issues": " ".join(runs[job]["issues"]) if job in runs else "missing",
                **dict(zip(learn.COLUMNS, times.get(job) or [None] * 6, strict=True)),
                "loss_fs": losses.get(job),
            }
        )
    summary = {
        "task": task,
        "pair": int(task[1]),
        "variant": int(task[3]),
        "state": "missing" if missing else "disqualified" if invalid else "complete",
        "invalid": " ".join(missing + invalid),
        "best_fs": min(losses.values()) if losses else None,
        "leaders": len(ballots["mapped"]["ties"]),
    }
    base = task + "-" + ballots["mapped"]["chosen"]
    for k in SELECTORS:
        choice = task + "-" + ballots[k]["chosen"]
        need(choice in menu, "unknown selector")
        summary[k] = choice
        summary[k + "_fs"] = losses.get(choice)
        summary[k + "_changed_map"] = int(screen[choice]["map"] != screen[base]["map"])
        summary[k + "_reduction_fs"] = losses[base] - losses[choice] if losses else None
    bound = pilot.lifetime(times, base, summary["scenarios"]) if losses else None
    return summary, rows, bound


def compare(plans, times, eligible):
    by_job = {r["job"]: r for r in times}
    scored = []
    for planned in plans:
        name = planned["task"]
        a, b = [by_job[name + "-" + planned[k]] for k in ("first", "second")]
        x = a["mapped_fs"] - b["mapped_fs"]
        need(abs(x) == int(planned["margin_fs"]), "wrong pair forecast")
        y = None
        if name in eligible:
            y = max(a["tt_left_fs"], a["tt_right_fs"]) - max(
                b["tt_left_fs"], b["tt_right_fs"]
            )
        scored.append(
            {
                "task": name,
                "first": planned["first"],
                "second": planned["second"],
                "first_per_map": int(a["first"] == a["job"] and b["first"] == b["job"]),
                **{
                    k: int(planned[k])
                    for k in (*ORDERS, "opposed", "predicted_reversals")
                },
                "delta_mapped_fs": x,
                "delta_typical_fs": y,
                "reversal": None if y is None else int(x * y < 0),
                "tie": None if y is None else int(x * y == 0),
                "large_reversal": None
                if y is None
                else int(x * y < 0 and min(abs(x), abs(y)) > 50000),
            }
        )
    return scored


def count_pairs(group):
    considered = [x for x in group if x["reversal"] is not None]
    return {
        "pairs": len(group),
        "scored": len(considered),
        "reversals": sum(r["reversal"] for r in considered),
        "ties": sum(r["tie"] for r in considered),
        "above_50ps": sum(r["large_reversal"] for r in considered),
        "tasks_with_reversal": len({r["task"] for r in considered if r["reversal"]}),
    }


def searches(pairs):
    groups = {"all": pairs}
    groups.update({k: [p for p in pairs if p[k]] for k in ORDERS})
    a, b = "scenarios", "margin"
    groups["only_scenarios"] = [p for p in pairs if p[a] and not p[b]]
    groups["only_margin"] = [p for p in pairs if p[b] and not p[a]]
    return {
        "all": {k: count_pairs(g) for k, g in groups.items()},
        "first_per_map": {
            k: count_pairs([p for p in g if p["first_per_map"]])
            for k, g in groups.items()
        },
        "simulation_fill": sum(not r["opposed"] for r in groups["simulation"]),
        "joint": {
            i + "-" + j: count_pairs([r for r in groups[i] if r[j]])
            for i, j in combinations(ORDERS, 2)
        },
    }


def counts(rows, selector):
    values = pilot.cohort(rows, selector)
    if rows:
        excess = [r[selector + "_fs"] - r["best_fs"] for r in rows]
        values.update(
            excess_fs=sum(excess),
            max_excess_fs=max(excess),
            mean_saving_fs=str(Fraction(values["reduction"]["sum_fs"], len(rows))),
        )
    return values


def census(now):
    """Recover earlier absolute losses from the original six periods."""
    cases.load()
    revised = {row["task"]: row for row in now}
    modes = ("mapped", *cases.POLICIES)
    frame = []
    for root, tag in ((cases.FIRST, "pilot"), (cases.SECOND, "selective")):
        info = cases.read_csv(root, "tasks.csv", "task")
        timetable = cases.read_csv(root, "timing.csv", "job")
        for name, old in sorted(info.items()):
            line = {"task": name, "study": tag, "state": "complete"}
            if name in revised:
                current = revised.pop(name)
                need(old["state"] == "skipped", "replacing observed timing")
                line.update(study="consensus", state=current["state"])
                for key in modes:
                    need(old[key] == current[key], "prior ballot changed")
                    line[key] = old[key]
                    line[key + "_fs"] = current[key + "_fs"]
            else:
                jobs = [name + "-" + method for method in METHODS]
                table = {k: [int(timetable[k][c]) for c in cases.COLS] for k in jobs}
                loss = learn.loss(table)
                for key in modes:
                    value = loss[old[key]]
                    suffix = "_fs" if tag == "pilot" else "_loss_fs"
                    need(int(old[key + suffix]) == value, "old routed value changed")
                    line[key], line[key + "_fs"] = old[key], value
            frame.append(line)
    need(
        len(frame) == len({r["task"] for r in frame}) == 64 and not revised,
        "task census",
    )
    view = json.loads((cases.SECOND / "records/summary.json").read_bytes())["rules"]
    stats = {}
    for key, group in (
        ("remaining", [r for r in frame if r["study"] != "pilot"]),
        ("pooled_tasks", frame),
    ):
        if any(r["state"] != "complete" for r in group):
            stats[key] = None
            continue
        totals = {m: sum(r[m + "_fs"] for r in group) for m in modes}
        for method in cases.POLICIES:
            need(
                totals["mapped"] - totals[method]
                == view[key][method]["all_eligible_sum_fs"],
                "contradiction of earlier conditional contrast",
            )
        stats[key] = {"tasks": len(group), "sum_loss_fs": totals}
    return frame, stats


def analyze(doc, screen, runs):
    need(
        runs.keys() <= {j for case in doc["cases"].values() for j in case["jobs"]},
        "unknown report",
    )
    tasks, times, sensitivity = [], [], {}
    for name, case in sorted(doc["cases"].items()):
        row, records, proof = evaluate(name, case, screen, runs)
        tasks.append(row)
        times.extend(records)
        if proof is not None:
            sensitivity[name] = proof
    eligible = [r for r in tasks if r["state"] == "complete"]
    with (predict.HERE / "pairs.csv").open(newline="") as stream:
        compared = compare(csv.DictReader(stream), times, set(sensitivity))
    need(len(tasks) == 37 and len(compared) == 1665, "incomplete design")
    frame, historical = census(tasks)
    status = "withheld"
    bounds = None
    if len(eligible) == len(tasks):
        status = (
            "passed"
            if sum(r["scenarios_reduction_fs"] for r in tasks) > 0
            else "failed"
        )
        bounds = {
            str(r): [
                sum(item["endpoints"][str(r)][i] for item in sensitivity.values())
                for i in (0, 1)
            ]
            for r in pilot.BUDGETS
        }
    report = {
        "schema": "sv-consensus-results-1",
        "physical": False,
        "approved": False,
        "forecast_revision": admit.place.REVISION,
        "runs": sha(admit.INDEX),
        "primary": status,
        "committed_menus": len(tasks),
        "confirmed": len(eligible),
        "reported_sources": len(runs),
        "settings": learn.COLUMNS,
        "primary_bounds_quarter_fs": bounds,
        "ineligible": [r["task"] for r in tasks if r["state"] != "complete"],
        "pair_search": searches(compared),
        "rules": {
            label: {k: counts(group, k) for k in SELECTORS}
            for label, group in (
                ("all", eligible),
                ("unique", [r for r in eligible if r["leaders"] == 1]),
                ("tied", [r for r in eligible if r["leaders"] > 1]),
            )
        },
        "revisited": historical,
    }
    return report, {
        "tasks.csv": csv_data(tasks),
        "timing.csv": csv_data(times),
        "census.csv": csv_data(frame),
        "comparisons.csv": csv_data(compared),
        "sensitivity.json": canonical(sensitivity),
        "summary.json": canonical(report),
    }


def check(record=False):
    report, output = analyze(*admit.read())
    for name, raw in output.items():
        path = admit.DATA / name
        need(
            (record and not path.exists()) or path.read_bytes() == raw,
            "changed score " + name,
        )
    for name, raw in output.items():
        path = admit.DATA / name
        if record and not path.exists():
            put(path, raw)
        need(path.read_bytes() == raw, "result readback")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    answer = check(cli.parse_args().record)
    print("Primary", answer["primary"], "eligible", answer["confirmed"])
    print(answer["pair_search"]["all"])
    print("Pre-silicon estimates only. HOLD.")
