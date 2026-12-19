"""Build the printed metrics directly from both extracted panels."""

import json
from fractions import Fraction as Q
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "benchmark/cutmap"
NAME = "cut-transfer"
PIN = "1b190fc0cc79d0bd5e15cb8db649881f7e3c7002"
INPUTS = [
    "benchmark/cutmap/" + n
    for n in (
        "plan.md",
        "method.md",
        "predictions.json",
        "verdict.json",
        "rounding/witness.json",
        "records/left.json",
        "records/right.json",
        "records/prepare.json",
        "records/functional.json",
        "records/cut-left.json",
        "records/cut-right.json",
        "records/cut-prepare.json",
    )
]
REFS = {
    "release": "4b6f5437986e57ada72abc386c2e08776866a7ef",
    "openabc": "2110.11292",
    "cross": "1811.06017",
    "adaptive": "2612.11467",
    "yosys": "research.jku.at/en/publications/yosys-a-free-verilog-synthesis-suite/",
    "abc": "people.eecs.berkeley.edu/~alanmi/publications/2010/cav10_abc.pdf",
    "road": "austinrovin.ski/pubs/ajayi2019openroad.pdf",
    "compiler": "gcc.gnu.org/onlinedocs/gcc-14.2.0/gcc/Optimize-Options.html",
    "pdk": "github.com/IHP-GmbH/IHP-Open-PDK",
}
ANCHORS = ["Abstract", "496", "25 ps", "22.133", "0.008", "539", "References"]
LABELS = {
    "direct": "Behavioral",
    "signed": "Signed digits",
    "joint": "Joint search",
    "parity": "Parity proposal",
    "zero": "Zero weights",
    "float": "Floating weights",
    "quantized": "Quantized weights",
    "ticks": "Select by ticks",
    "depth": "Select by depth",
    "fpga_ps": "Select by FPGA period",
    "ideal_fs": "Select by ideal period",
}


def read(name):
    return json.loads((BASE / (name + ".json")).read_bytes())


def need(test):
    if not test:
        raise ValueError("table differs from published outcomes")


def panel(k):
    return {(a["task"], a["method"]): a for a in read("records/" + k)["panel"]}


def percent(q):
    return format(100 * float(q), ".3f")


def stat(q):
    return percent(Q(q["num"], q["den"]))


def generate():
    book = read("predictions")
    result = read("verdict")
    records = {s: panel(s) for s in ("prepare", "left", "right")}
    methods = book["tie_order"]
    need(
        len(methods) == 7
        and len(records["prepare"]) == 182
        and read("records/functional")["checks"] == 11927552
    )
    out = []

    def macro(name, value):
        out.append("\\newcommand{\\" + name + "}{" + str(value) + "}")

    rows, signs, shifts = [], [], []
    code = {}
    for group, tasks in book["draw"].items():
        contrasts = []
        labels = {}
        reversals = []
        for t in tasks:
            periods = {
                m: max(
                    records[s][t, m][s]["views"]["tt"]["period_fs"]
                    for s in ("left", "right")
                )
                for m in methods
            }
            best = min(periods.values())
            gap = periods["quantized"] - periods["zero"]
            ideal = (
                records["prepare"][t, "quantized"]["ideal"]["period_fs"]
                - records["prepare"][t, "zero"]["ideal"]["period_fs"]
            )
            if ideal * gap < 0:
                reversals.append((t, ideal, gap))
            contrasts.append(Q(gap, best))
            for m in LABELS:
                choice = book["orders"][t]["choice"].get(m, m)
                labels.setdefault(m, []).append(Q(periods[choice], best) - 1)
        obs = result["summary"][group]
        check = obs["int8_minus_zero"]["tt"]
        avg = sum(contrasts) / len(tasks)
        need(
            avg == Q(check["mean_difference"]["num"], check["mean_difference"]["den"])
            and len(reversals) == obs["order_changes"]["ideal_fs_to_tt"]["flips"]
        )
        code[group] = (labels, avg, reversals)
        for m, scores in labels.items():
            need(
                abs(
                    float(sum(scores) / len(scores)) * 100
                    - obs["scores"]["tt"][m]["mean_pct"]
                )
                < 1.0e-8
            )
    for m, name in LABELS.items():
        a = code["sample"][0][m]
        b = code["stress"][0][m]
        rows.append(
            " & ".join(
                [
                    name,
                    str(a.count(0)),
                    percent(sum(a) / len(a)),
                    percent(max(a)),
                    str(b.count(0)),
                    percent(sum(b) / len(b)),
                ]
            )
            + r" \\"
        )
    macro("PolicyRows", "\n" + "\n".join(rows) + "\n")
    for key, title in (
        ("left", "Left only"),
        ("right", "Right only"),
        ("tt", "Typical maximum"),
        ("ff", "Fast maximum"),
        ("ss", "Slow maximum"),
    ):
        r = result["summary"]["sample"]["int8_minus_zero"][key]
        signs.append(
            " & ".join(
                [
                    title,
                    " / ".join(map(str, r["wins_ties_losses"])),
                    stat(r["mean_difference"]),
                    *map(stat, r["box_difference"]),
                ]
            )
            + r" \\"
        )
    macro("SensitivityRows", "\n" + "\n".join(signs) + "\n")
    for t, x, y in code["sample"][2]:
        a, b = t[1:].split("x")
        shifts.append(f"{a}, {b} & ${x / 1000:+.3f}$ & ${y / 1000:+.3f}$" + r" \\")
    macro("FlipRows", "\n" + "\n".join(shifts) + "\n")
    for group, letter in (
        ("sample", "MainGap"),
        ("stress", "StressGap"),
        ("controls", "ControlGap"),
    ):
        macro(letter, percent(code[group][1]))
    v = result["summary"]["sample"]["order_changes"]
    need(
        [v[k + "_to_tt"]["flips"] for k in ("ticks", "fpga_ps", "ideal_fs")]
        == [7, 9, 4]
    )
    bodies = [r[s] for s in ("left", "right") for r in records[s].values()]
    need(
        sum(t["nets"] for t in bodies) == 64303
        and sum(t["connectivity"]["terminals"] for t in bodies) == 190846
    )
    need(
        sum(r["ideal"]["limit_violations"] for r in records["prepare"].values()) == 210
    )
    probe = read("rounding/witness")
    need(probe["changed_initial_picks"] == [68])
    for k, d in probe["calculation"].items():
        need(d["pick"] == {"fused": 259, "separate": 263}[k])
    return ("\n".join(out) + "\n").encode("ascii")
