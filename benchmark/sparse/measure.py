"""Score the two immutable series on the same routed jobs, including missing targets."""

import argparse
import csv
import io
from collections import Counter
from fractions import Fraction
from itertools import combinations, product

from . import choices, engine, issue, lock, population, routes
from .program import CONTROLS, HERE, MODES, canonical, need, sha

PRIMARY = ("tt", "both")
PHYSICAL = tuple(product(("tt", "ff", "ss"), ("both", *engine.SIDES)))
ROLES = ("first", "replay")
READINGS = ("literal", "connected")
FOLDER = HERE / "records"


def views(row, reading):
    """A one-sided result can inform a sensitivity report even if the other side failed."""
    need(reading in READINGS, "annotation rule")
    available = {}
    for corner in ("tt", "ss", "ff"):
        sides = []
        for side in engine.SIDES:
            value = None
            if "error" not in row:
                record = row["sides"][side]
                review = record if reading == "literal" else row["net_audit"][side]
                if not review["issues"]:
                    value = record["views"][corner]["period_fs"]
            available[corner, side] = value
            sides.append(value)
        available[corner, "both"] = max(sides) if None not in sides else None
    return available


def sign(a, b, tolerance=0):
    if a is None or b is None:
        return None
    return 1 if a - b > tolerance else -1 if b - a > tolerance else 0


def relation(predicted, observed):
    if None in (predicted, observed):
        return "unresolved"
    if not predicted or not observed:
        return (
            "both_tie"
            if predicted == observed
            else "predictor_tie"
            if not predicted
            else "outcome_tie"
        )
    return "preserved" if predicted == observed else "reversed"


def loss(period, values):
    """Return an exact fraction, including censoring when the oracle is incomplete."""
    if period is None:
        return ("unresolved", None)
    candidates = [v for v in values if v is not None]
    need(period in candidates and min(candidates) > 0, "period menu")
    return (
        "exact" if len(candidates) == len(values) else "lower_bound",
        Fraction(period, min(candidates)) - 1,
    )


def compare_delta(control, trial, tolerance=0):
    order = sign(control, trial, tolerance)
    if order is None:
        return "unresolved"
    return "gain" if order == 1 else "loss" if order == -1 else "tie"


def percent(value):
    return None if value is None else f"{float(value * 100):.6f}"


def task_rows(data, periods, role, task, condition):
    selection = data["cohorts"][role][task]
    menu = selection["available"]
    layout = {k: periods[j][condition] for k, j in menu.items()}
    ballots = selection["ballots"]
    control = ballots["base"]["chosen"]
    for policy, r in ballots.items():
        candidate = r["chosen"]
        chosen = layout[candidate]
        status, gap = loss(chosen, list(layout.values()))
        subset = [
            v
            for k, v in layout.items()
            if k in CONTROLS or k == policy or policy in ("unit", "ideal")
        ]
        local_status, local_gap = loss(chosen, subset)
        ref = layout[control]
        yield {
            "task": task,
            "policy": policy,
            "chosen": candidate,
            "ties": " ".join(r["ties"]),
            "control": control,
            "included": int(policy in menu) if policy in MODES else None,
            "period_fs": chosen,
            "control_fs": ref,
            "control_minus_chosen_fs": None if None in (ref, chosen) else ref - chosen,
            "decision": compare_delta(ref, chosen),
            "decision_50ps": compare_delta(ref, chosen, 50000),
            "loss_status": status,
            "loss_pct": percent(gap),
            "menu_status": local_status,
            "menu_loss_pct": percent(local_gap),
        }


def pairs(data, periods, role, task, condition):
    selection = data["cohorts"][role][task]
    menu = selection["available"]
    for a, b in combinations(sorted(menu), 2):
        x, y = [data["screen"][menu[k]] for k in (a, b)]
        u, v = [periods[menu[k]][condition] for k in (a, b)]
        group = next(
            (g for g in ("reference", "stress") if [a, b] in selection["samples"][g]),
            "remainder",
        )
        steps = [r["logic"]["ticks"] for r in (x, y)]
        ideal = [r["ideal"]["period_fs"] for r in (x, y)]
        row = {
            "task": task,
            "a": a,
            "b": b,
            "sample": group,
            "a_job": menu[a],
            "b_job": menu[b],
            "same_source": int(menu[a] == menu[b]),
            "same_map": int(x["map"] == y["map"]),
            "ticks_gap": steps[0] - steps[1],
            "ideal_gap_fs": ideal[0] - ideal[1],
            "routed_gap_fs": None if None in (u, v) else u - v,
        }
        for t, suffix in ((0, ""), (50000, "_50ps")):
            actual = sign(u, v, t)
            row["ideal" + suffix] = relation(sign(*ideal, t), actual)
            row["unit" + suffix] = relation(sign(*steps), actual)
        yield row


def selections(rows):
    summary = {}
    for policy in ("base", *MODES, "unit", "ideal"):
        selected = [r for r in rows if r["policy"] == policy]
        need(len(selected) == 32, "tasks per policy")
        valid = [
            r["control_minus_chosen_fs"]
            for r in selected
            if r["decision"] != "unresolved"
        ]
        summary[policy] = {
            "tasks": len(selected),
            "changed": sum(r["control"] != r["chosen"] for r in selected),
            "outcomes": dict(Counter(r["decision"] for r in selected)),
            "robust": dict(Counter(r["decision_50ps"] for r in selected)),
            "total_savings_fs_resolved": sum(valid),
            "resolved": len(valid),
        }
    return summary


def comparison_table(rows):
    summary = {}
    for subset in ("all", "reference", "stress", "remainder"):
        selected = [r for r in rows if subset == "all" or r["sample"] == subset]
        summary[subset] = {
            "pairs": len(selected),
            "same_source": sum(r["same_source"] for r in selected),
            "same_map": sum(r["same_map"] for r in selected),
            **{
                k: dict(Counter(r[k] for r in selected))
                for k in ("unit", "ideal", "unit_50ps", "ideal_50ps")
            },
        }
    need(
        summary["all"]["pairs"] == 752 and summary["reference"]["pairs"] == 96,
        "pair census or draw",
    )
    return summary


def changed_sources(data, outcomes, periods):
    changes = []
    for task, relation_type in population.population()[0]["comparison"].items():
        if relation_type in ("same", "both_miss"):
            continue
        group, label = task.split("-")
        selection = [data["cohorts"][role][group] for role in ROLES]
        a, b = [r["available"][label] for r in selection]
        mapped = [data["screen"][key] for key in (a, b)]
        original, again = [periods[key][PRIMARY] for key in (a, b)]
        base_job, trial_job = outcomes[a], outcomes[b]
        changes.append(
            {
                "case": group,
                "label": label,
                "change": relation_type,
                "first": a,
                "replay": b,
                "same_map": int(mapped[0]["map"] == mapped[1]["map"]),
                "ideal_delta_fs": mapped[1]["ideal"]["period_fs"]
                - mapped[0]["ideal"]["period_fs"],
                "routed_delta_fs": None
                if None in (original, again)
                else again - original,
                "same_def": int(
                    all(
                        base_job.get("sides", {}).get(k, {}).get("def_sha256")
                        == trial_job.get("sides", {}).get(k, {}).get("def_sha256")
                        for k in engine.SIDES
                    )
                )
                if "error" not in base_job and "error" not in trial_job
                else None,
            }
        )
    need(len(changes) == 32, "replication panel")
    return changes


def comparisons(data, role, periods, condition):
    tasks = data["cohorts"][role]
    ballots = [
        r for task in tasks for r in task_rows(data, periods, role, task, condition)
    ]
    pairwise = [
        r for task in tasks for r in pairs(data, periods, role, task, condition)
    ]
    return ballots, pairwise


def prices(data, periods, role):
    _, programs = issue.read(role)
    listing = []
    for name, row in data["cohorts"][role].items():
        p, m = int(name[1]), int(name[3])
        for k in lock.METHODS:
            job = row["available"].get(k)
            sol = programs.get((p, m, k))
            if not job:
                listing.append({"case": name, "label": k, "status": "unsolved"})
                continue
            seen = data["screen"][job]
            listing.append(
                {
                    "case": name,
                    "label": k,
                    "status": "qualified"
                    if periods[job][PRIMARY] is not None
                    else "unresolved",
                    "job": job,
                    "local_cost": sol["charge"] if sol else None,
                    "area_um2": seen["area_um2"],
                    "unit_ticks": seen["logic"]["ticks"],
                    "ideal_fs": seen["ideal"]["period_fs"],
                    **{
                        f"{view}_{side}_fs": v
                        for (view, side), v in periods[job].items()
                    },
                }
            )
    return listing


def summarize_one(data, reading, role, periods, ledger):
    table = {}
    for corner, side in PHYSICAL:
        ballots, orders = comparisons(data, role, periods, (corner, side))
        table[corner + "_" + side] = {
            "strategies": selections(ballots),
            "pairs": comparison_table(orders),
        }
        if (corner, side) == PRIMARY:
            prefix = {"interpretation": reading, "run": role}
            for kind, records in [
                ("decisions", ballots),
                ("pairs", orders),
                ("timing", prices(data, periods, role)),
            ]:
                ledger[kind].extend({**prefix, **r} for r in records)
    return table


def census(data, outcomes, ledger):
    result = {}
    for reading in READINGS:
        periods = {k: views(v, reading) for k, v in outcomes.items()}
        good = sum(v[PRIMARY] is not None for v in periods.values())
        changes = changed_sources(data, outcomes, periods)
        ledger["changes"].extend({"interpretation": reading, **r} for r in changes)
        result[reading] = {
            "qualified": good,
            "changed_sources": len(changes),
            "same_map": sum(r["same_map"] for r in changes),
            "different_period": sum(
                r["routed_delta_fs"] not in (None, 0) for r in changes
            ),
            "change_unavailable": sum(r["routed_delta_fs"] is None for r in changes),
            "series": {
                k: summarize_one(data, reading, k, periods, ledger) for k in ROLES
            },
        }
    return result


def encode(rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode()


def acquire():
    data = choices.read()
    outcomes = {}
    for p in range(4):
        doc = routes.read(p, data)
        need(not set(outcomes).intersection(doc["results"]), "duplicated jobs")
        outcomes.update(doc["results"])
    need(set(outcomes) == set(data["screen"]), "matched outcomes")
    return data, outcomes


def replay(save=False):
    data, outcomes = acquire()
    ledger = {name: [] for name in ("timing", "decisions", "pairs", "changes")}
    summary = {
        "predictions": choices.PIN,
        "layouts": sha(routes.INDEX),
        "schema": "sv-compressor-timing-1",
        "physical": False,
        "approved": False,
        "jobs": len(outcomes),
        "views": census(data, outcomes, ledger),
    }
    payload = {name + ".csv": encode(rows) for name, rows in ledger.items()}
    payload["scores.json"] = canonical(summary)
    if save:
        need(all(not (FOLDER / k).exists() for k in payload), "existing result")
        for k, v in payload.items():
            with (FOLDER / k).open("xb") as f:
                f.write(v)
    need(
        all((FOLDER / k).read_bytes() == v for k, v in payload.items()),
        "changed result",
    )
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    result = replay(cli.parse_args().record)
    for mode, doc in result["views"].items():
        print(mode, doc["qualified"], "of", result["jobs"], "qualify")
        for name, series in doc["series"].items():
            tt = series["tt_both"]
            print(name, "sparse", tt["strategies"]["sparse"])
            for group in ("all", "reference", "stress"):
                print(group, tt["pairs"][group]["ideal"])
