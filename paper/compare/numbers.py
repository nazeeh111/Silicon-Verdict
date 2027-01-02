"""Rebuild tables from frozen policy records and outcomes."""

import gzip
import json
from fractions import Fraction as Q
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAME = "what-to-measure"
PIN = "c2358001a4f733ed41cadcf56032074168dc0705"
BASE = "bench/filter/duel/"
INPUTS = (
    [
        BASE + k
        for k in (
            "audit.json",
            "conflicts.json",
            "overruns.py",
            "diagnose.py",
            "third.json",
            "plan.md",
            "routes.json",
            "devices.json",
            "challenge.json",
            "cases.json.gz",
            "solver.py",
            "check.py",
            "panel.py",
            "guard.py",
            "meter.py",
            "read_meter.py",
            "relative.py",
            "study.py",
            "challenge.py",
            "audit.py",
            "data.py",
        )
    ]
    + ["bench/filter/stress/" + k for k in ("paths.json", "live-paths.json")]
    + ["external/darus/data/" + k for k in ("forecasts.csv", "test.csv")]
    + [
        "external/shortlist/records/" + k
        for k in ("menus.csv", "predictions.csv", "test.csv")
    ]
)
ANCHORS = [
    "What should you measure",
    "The timing model",
    "What an answer proves",
    "The value of a reading",
    "What happens when forecasts fail",
    "Tests on routed",
    "Historical outcomes",
]
REFS = {
    "aj": "https://arxiv.org/abs/1501.02911",
    "av": "https://doi.org/10.1016/j.disopt.2005.07.001",
    "va": "https://arxiv.org/abs/2003.01899",
    "tim": "https://doi.org/10.1109/asap71856.2026.00032",
    "rtl": "https://arxiv.org/abs/2601.01765",
    "data": "https://doi.org/10.18419/DARUS-5866",
}


def check(ok):
    if not ok:
        raise ValueError("printed claim and archive disagree")


def load(name):
    return json.loads((ROOT / BASE / (name + ".json")).read_bytes())


def command(key, rows):
    body = "\n".join(" & ".join(map(str, row)) + r" \\" for row in rows)
    return "\\newcommand{\\" + key + "}{\n" + body + "\n}\n"


def generate():
    routes = load("routes")
    scores = load("audit")
    hardware = load("devices")
    extra = load("challenge")
    trials = load("third")
    archive = json.loads(gzip.decompress((ROOT / BASE / "cases.json.gz").read_bytes()))
    check(
        len(routes) == len(archive) == 111
        and len(hardware) == 708
        and len(extra) == 680
    )
    check(
        len(scores["guard"]) == 102
        and all(
            row["strict_misses"] == 0 and row["n"] == 340 for row in trials.values()
        )
    )
    summary = []
    for k, label in (
        ("shared", "Common"),
        ("one-free", "One exception"),
        ("separate", "Separate"),
    ):
        rs = [r for key, r in routes.items() if key.endswith("." + k)]

        def avg(m, block=rs):
            return f"{float(sum(Q(r[m][0]) - 1 for r in block) * 100 / len(block)):.4f}"

        def count(m, block=rs):
            return sum(Q(r["adaptive"][0]) < Q(r[m][0]) for r in block)

        check(len(rs) == 37)
        summary.append(
            [
                label,
                *[avg(m) for m in ("untested", "fixed", "greedy", "adaptive")],
                count("fixed"),
                count("greedy"),
            ]
        )
    raw = command("RouteRows", summary)
    example = archive["reserve-17-29.separate"]
    check(
        example["results"]["fixed"]["ratio"] == "633917/536682"
        and example["results"]["adaptive"]["ratio"] == "1002001/1000000"
    )
    check(
        example["meter"]["upper_ppm"] == 1000
        and example["loss"]["upper_ppm"] == 144855
        and example["loss"]["square"] == "634550917/484134500"
    )
    check(
        scores["readings"] == {"better": 31, "tie": 6, "worse": 0, "loss_matters": 35}
    )
    labels = [("reference", "Reference"), ("disagreement", "Disagreement")]
    rows = []
    for k, label in labels:
        t = scores["challenger"][k]
        check(t["n"] == t["all_returned"] == 340)
        rows.append(
            [
                label,
                t["in_model"],
                *[
                    t[m]["mistakes"]
                    for m in ("untested", "fixed", "greedy", "adaptive")
                ],
                t["adaptive"]["overruns"],
            ]
        )
    check(
        scores["challenger"]["reference"]["overrun_cases"]
        == ["reference.8.8", "reference.33.7"]
    )
    check(scores["challenger"]["disagreement"]["adaptive_vs_fixed"] == [36, 0])
    misses = load("conflicts")
    first = misses["reference.8.8"]
    other = misses["reference.33.7"]
    check(
        first["trajectory"] == []
        and first["conditional_excess_pct"] == "0.000000"
        and first["realized_excess_pct"] == "1.695352"
    )
    check(
        other["conditional_excess_pct"] == "4.514544"
        and other["realized_excess_pct"] == "4.579362"
        and other["tested_options_only"]["result"] == "COMPATIBLE ONLY"
        and other["full"]["smallest_conflicts"] == [["A", "C"], ["B", "C"], ["C", "D"]]
    )
    return (raw + command("FieldRows", rows)).encode("ascii")
