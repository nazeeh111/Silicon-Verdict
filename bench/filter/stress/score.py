"""Reconstruct the registered control runs on the exact same routed job set.

Every period here is an FPGA model estimate. Only the adaptive selection
order ran live. Other orders query the machine-readable tables in replay.
"""

import argparse
import sys
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import catalog as cat
import decision
import lane
import ledger
import order
import robust

RULES = ["adaptive", "declared", "lut", "depth", "nominal", "enumerate", "scalar"]
need = cat.need
PIN = "9573e85c7542fd2cb89b7335fce0c831fedd31d2"


def process(name, first, last, record):
    plan = record["plans"][name]
    group, task = name.split("-", 1)
    rows = record[group][task]
    designs = rows if group == "reserve" else rows["designs"]
    metrics = {
        key: {v: designs[key]["metrics"][v] for v in ("lut", "depth")}
        for key in plan["order"]
    }
    table = lane.history(plan, first)
    prefix = decision.stage(table)
    need(prefix == first["summary"]["outcome"], "wrong original evidence")
    block = {k: {} for k in table}
    for stage, current in [(first, True), (last, False)]:
        for obj in stage["jobs"]:
            v = obj["request"]
            m, s = v["design"], str(v["seed"])
            need(s not in block[m], "duplicate")
            block[m][s] = {k: obj[k] for k in ("nominal", "period")}
            block[m][s].update(initial=current, segments=obj["lines"])
            if not current:
                lane.put(plan, table, obj)
    table = order.declared(plan["order"], plan["seeds"], table)
    answer = decision.stage(table)
    need(answer == last["summary"]["outcome"], "wrong audit evidence")
    controls = {rule: order.replay(table, rule, metrics) for rule in RULES}
    queries = [row["query"] for row in first["summary"]["trace"]]
    actual = controls["adaptive"]
    need(
        queries == actual["queries"] and prefix["choice"] == actual["choice"],
        "different adaptive run",
    )
    for rule in RULES[:-1]:
        need(controls[rule]["decision"] == answer["status"], "incompatible decisions")
    best = answer["bounds"]["choice"]
    if prefix["choice"]:
        hindsight = robust.minimum(table, prefix["choice"], robust.MAIN, robust.ONE)[
            "jobs"
        ]
    else:
        hindsight = answer["proof"]["jobs"]
    bound = 6 if prefix["choice"] else 8
    timing = {
        m: max(sum(v["nominal"]) for v in row.values()) for m, row in block.items()
    }
    ref = controls["scalar"]["choice"]
    need(timing[ref] == min(timing.values()), "nominal selection")
    risk = {m: robust.radius(table, m) for m in table}
    return {
        "metrics": metrics,
        "period_ps": timing,
        "initial": prefix,
        "complete": answer,
        "controls": controls,
        "radii": risk,
        "minimax": best,
        "historical_minimum": hindsight,
        "proof_floor": bound,
        "above_floor": actual["jobs"] - bound,
        "nominal_certified": Q(controls["scalar"]["full_excess"]) == 0,
    }, block


def build():
    record = cat.decode((HERE / "queue.json").read_bytes())
    first = cat.archive(HERE / "first.json.z")
    late = cat.archive(HERE / "rest.json.z")
    need(set(first) == set(late) == set(record["plans"]), "tasks")
    out = {}
    tables = {}
    for name, plan in record["plans"].items():
        need(plan["policy"] == decision.DEFAULT.fields(), "policy")
        group, label = name.split("-", 1)
        item, block = process(name, first[name], late[name], record)
        out.setdefault(group, {})[label] = item
        tables.setdefault(group, {})[label] = block
    return {"selection": PIN, "groups": out, "measurements": 0, "jobs": 120}, tables


def display(data):
    for group, rows in data["groups"].items():
        totals = Counter()
        print(group, list(RULES))
        for label, row in rows.items():
            costs = {k: v["jobs"] for k, v in row["controls"].items()}
            totals.update(costs)
            choice = row["initial"]["choice"]
            scalar = row["controls"]["scalar"]
            losses = [
                round(100 * float(Q(row["controls"][k]["first_excess"])), 3)
                for k in RULES[:4]
            ]
            radius = row["radii"][choice] if choice else None
            print(
                label,
                choice,
                list(costs.values()),
                "scalar",
                scalar["choice"],
                scalar["full_excess"],
                "first losses %",
                losses,
                "best",
                row["minimax"],
                row["complete"]["bounds"]["excess"],
                "critical radius",
                radius["radius"] if radius else "-",
            )
        print(
            group,
            dict(totals),
            "earliest",
            sum(r["above_floor"] == 0 for r in rows.values()),
            "nominal survives",
            sum(r["nominal_certified"] for r in rows.values()),
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("--first", action="store_true")
    opts = cli.parse_args()
    report, panel = build()
    display(report)
    ledger.same("live-results.json", report, opts.first)
    ledger.same("live-paths.json", panel, opts.first)
