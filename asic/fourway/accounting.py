"""Explain the limiting setup check without attributing a causal effect to the swap."""

import argparse
import csv
import itertools
import json
from decimal import Decimal
from pathlib import Path

from asic.accumulator.study import unpack
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import chains as c
from . import delivery, score
from . import stage as s

PRIOR = "084f050c6326cfb7a17d2437c289e733c520260c4400287d675c8ff472855784"
COMPONENTS = ("skew", "clock_to_q", "cell", "wire", "uncertainty", "setup", "common")
OUT = c.ROOT / "accounting.json"


def read_benchmark():
    file = (
        Path(__file__).resolve().parents[2]
        / "benchmark/portability/records/periods.csv"
    )
    require(digest(file.read_bytes()) == PRIOR, "different reference study")
    with file.open() as rows:
        records = [x for x in csv.DictReader(rows) if x["task"] == "k21x25"]
    names = s.METHODS
    require(
        len(records) == 4
        and {r["method"] for r in records} == set(names)
        and all(
            r["cohort"] == "test"
            and r["eligible"] == "True"
            and int(r["routed"]) == max(int(r["left_tt"]), int(r["right_tt"]))
            for r in records
        ),
        "incomplete prior benchmark",
    )
    screens = {}
    for column in ("ticks", "depth", "fpga", "ideal", "routed"):
        periods = {r["method"]: int(r[column]) for r in records}
        screens[column] = {
            "values": periods,
            "winners": sorted(
                k for k, v in periods.items() if v == min(periods.values())
            ),
        }
    require(
        screens["fpga"]["winners"] == ["binary"]
        and screens["routed"]["winners"] == ["skew"],
        "wrong forecast",
    )
    return screens


def components(p, index):
    _, exact = score.arithmetic(p, "max")
    rows = p["source_path"]
    launch = index[p["startpoint"][:-2]]
    target = index[p["endpoint"][:-2]]
    require(len(rows) % 2 == 0 and target // 8 == launch // 8, "unpaired wire ends")
    clock = score.fs(p["source_clock_path"][-1])
    capture = score.fs(p["target_clock_path"][-1])
    cell = wire = Decimal(0)
    for pos, (a, b) in enumerate(itertools.pairwise(rows)):
        delay = score.fs(b) - score.fs(a)
        if pos % 2 == 0:
            require(
                a["net"] == b["net"] and a["sv_transition"] == b["sv_transition"],
                "wire continuity",
            )
            wire += delay
        else:
            require(
                a["instance"] == b["instance"] and a["cell"] == b["cell"],
                "cell continuity",
            )
            cell += delay
    terms = {
        "skew": clock - capture,
        "clock_to_q": score.fs(rows[0]) - clock,
        "cell": cell,
        "wire": wire,
        "uncertainty": 250000,
        "setup": score.fs(p, "margin"),
        "common": -score.fs(p, "crpr"),
    }
    require(sum(terms.values()) == exact, "nonadditive check")
    period = score.t.PERIOD - round(score.fs(p, "slack"))
    values = {name: round(terms[name]) for name in COMPONENTS}
    residual = period - sum(values.values())
    require(abs(residual) <= 10, "printed precision")
    return {
        "launch": launch,
        "endpoint": target,
        "period_fs": period,
        "components_fs": values,
        "rounding_fs": residual,
        "arcs": len(rows) // 2 - 1,
        "sequence": [q["cell"] for q in rows[1:-1:2]],
    }


def account(reports, index, expect):
    checks = json.loads(reports["held_max.json"], parse_float=Decimal)["checks"]
    ids = [index[p["endpoint"][:-2]] for p in checks]
    require(len(ids) == len(set(ids)) == 107, "duplicate or missing endpoint")
    grouped = {str(k): [] for k in c.LANES}
    for p, i in zip(checks, ids, strict=True):
        if i // 8 in c.LANES:
            grouped[str(i // 8)].append(components(p, index))
    decisions = {}
    for lane, records in grouped.items():
        require(
            len(records) == 8 and {r["endpoint"] % 8 for r in records} == set(range(8)),
            "byte",
        )
        ordered = sorted(records, key=lambda v: (-v["period_fs"], v["endpoint"]))
        require(
            ordered[0]["period_fs"] == expect["lanes_fs"][lane], "different worst path"
        )
        decisions[lane] = {
            "winner": ordered[0],
            "ties": sum(r["period_fs"] == ordered[0]["period_fs"] for r in ordered),
            "next_gap_fs": ordered[0]["period_fs"] - ordered[1]["period_fs"],
        }
    results = {}
    for name, group in expect["groups"].items():
        pairs = [decisions[str(i)]["winner"] for i in group]
        top = max(pairs, key=lambda v: v["period_fs"])
        require(top["period_fs"] == expect["worst_fs"][name], "method period")
        results[name] = {
            "worst_lane": top["endpoint"] // 8,
            "copy_gap_fs": abs(pairs[0]["period_fs"] - pairs[1]["period_fs"]),
            "winner": top,
        }
    return {"lane": decisions, "method": results}


def contrast(a, b):
    terms = {k: b["components_fs"][k] - a["components_fs"][k] for k in COMPONENTS}
    delta = b["period_fs"] - a["period_fs"]
    diff = b["rounding_fs"] - a["rounding_fs"]
    require(delta == sum(terms.values()) + diff, "decomposition")
    return {
        "exchange_minus_primary_fs": delta,
        "components_fs": terms,
        "rounding_fs": diff,
        "same_output": a["endpoint"] % 8 == b["endpoint"] % 8,
        "same_input": a["launch"] % 8 == b["launch"] % 8,
        "same_sequence": a["sequence"] == b["sequence"],
    }


def calculate():
    result = score.read()
    table = read_benchmark()
    rows = {}
    for mode, run in result["layouts"].items():
        record = c.ROOT / mode / (mode + ".json")
        receipt = (c.ROOT / mode / (score.t.JOBS[mode] + ".json")).read_bytes()
        require(
            digest(receipt) == run["run"]
            and digest(record.read_bytes())
            == json.loads(receipt)["manifest"]["files"][
                "audit/fourway/reports/" + record.name
            ],
            "wrong source",
        )
        data = json.loads(record.read_bytes())
        raw = unpack(data["responses"])
        rows[mode] = {
            k: account(raw["held"][k], data["state"], run["static"][k]) for k in CORNERS
        }
    changes = {}
    for k in CORNERS:
        changes[k] = {
            method: contrast(*(rows[m][k]["method"][method]["winner"] for m in c.PAIRS))
            for method in s.METHODS
        }
    return {
        "schema": "sv-four-accounting-1",
        "outcome": score.PIN,
        "previous": PRIOR,
        "benchmark": table,
        "physical": False,
        "approved": False,
        "evidence": "asic_timing_accounting",
        "layouts": rows,
        "change": changes,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    answer = calculate()
    delivery.save(OUT, formatted(answer), args.record)
    for m, l in answer["layouts"].items():
        for n, v in l["tt"]["method"].items():
            row = v["winner"]
            print(
                m,
                n,
                "lane",
                v["worst_lane"],
                "bit",
                row["launch"] % 8,
                row["endpoint"] % 8,
                "arcs",
                row["arcs"],
                "copy gap",
                v["copy_gap_fs"],
                row["components_fs"],
            )
    for n, v in answer["change"]["tt"].items():
        print(n, v)
