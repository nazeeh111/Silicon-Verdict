"""Bind the four hypotheses, full counter closure and independently reconstructed drive."""

import argparse
import json
import re
from decimal import Decimal
from pathlib import Path

from characterization.library import verify
from characterization.transient.reduce import Circuit
from manufacturing import monitor
from manufacturing.records import TOP, digest, formatted, require

from ..aperture import circuit, decks, predict, prime, simulate
from ..stored import inventory

HERE = Path(__file__).resolve().parent
PLAN = "220aa0bf8e2772816032c51a5828914d48de5c5ebec038c5bb4bcc90423ad390"
RESULT = "cf426794227e7e40ceb09a7522e2e6d0154fbb5bc00bd6cb71ac7b42dbb781dd"
LOCK = "23dc15a8a9a8b2fab17a939a4b908dc07913bdf436fd1d8bd0b6de2a355fa13b"
REGISTRY = HERE / "frozen.json"
LAYOUTS = {"fir35": "calibration", "sub": "later"}
ARMS = ("conventional", "graph")
CONDITIONS = ("wide", "initial", "center", "fine")
VIEWS = predict.VIEWS
PROGRAMS = {
    "fir35_conventional": ([43, 76, 43, 77], 7, "direct", 122),
    "fir35_graph": ([59, 16, 57, 16], 7, "direct", 124),
    "sub_conventional": ([128, 0, 128, 4], 7, "alternative", 122),
    "sub_graph": ([0, 16, 0, 0], 4, "direct", 86),
}
STAGE = "transient-stored"


def function(task, a, b):
    require(task in LAYOUTS, "unregistered task")
    return ((3 * a + 5 * b) if task == "fir35" else (a - b)) % 256


def forecast():
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "plan changed")
    raw = (inventory.model.ROOT / "result.json").read_bytes()
    require(digest(raw) == RESULT, "new timing input")
    record = json.loads(raw)
    require(
        record["physical"] is record["approved"] is False
        and record["forecast"] == inventory.LOCK,
        "unregistered result",
    )
    old = inventory.locked()
    entries = {}
    for key, methods in record["probes"].items():
        trial = methods["stored"]
        pred = trial["joint"]["0"]["uncertainty"]["25"]
        if not pred["passes"]:
            continue
        task, arm = key.split("_")
        origin = old[LAYOUTS[task]]
        comparison = origin["comparisons"][key]
        chosen = comparison["stored"]
        word, bit, order, n = PROGRAMS[key]
        require(
            chosen["stimulus"] == word
            and chosen["output"] == bit
            and trial["order"] == order
            and trial["input"] == [chosen[k] for k in ("initial", "flipped", "output")],
            "wrong hypothesis",
        )
        a, b, x, y = word
        flip = chosen["flipped"]
        require((a ^ x) + ((b ^ y) << 8) == 1 << flip, "not a single change")
        before, after = [(function(task, u, v) >> bit) & 1 for u, v in ((a, b), (x, y))]
        require(
            before != after and before == comparison["evaluations"]["stored"]["before"],
            "missing transition",
        )
        bits = (
            ([after] * 2 + [before] * 2)
            if order == "direct"
            else ([before] * 2 + [after] * 2)
        )
        rows = {}
        for c in VIEWS:
            w = pred["open_fs"][c]
            two = w["midpoint_twice_fs"]
            require(
                two == w["lower_fs"] + w["upper_fs"] and w["lower_fs"] < w["upper_fs"],
                "not the exact midpoint",
            )
            rows[c] = {
                "period_ps": str(Decimal(two) / 2000),
                "bits": {
                    "stored": bits,
                    "all_new": [after] * 4,
                    "all_old": [before] * 4,
                    "reverse": bits[::-1],
                },
            }
        entries[key] = {
            "task": task,
            "arm": arm,
            "order": order,
            "lanes": comparison["lanes"],
            "registers": n,
            "stimulus": word,
            "output": bit,
            "flipped": flip,
            "old": before,
            "new": after,
            "gds_sha256": origin["gds"],
            "corner": rows,
        }
    require(entries.keys() == PROGRAMS.keys(), "partial population")
    return entries


def labels(case):
    n = case["flipped"]
    target = [f"lane_{i}.sampled[{case['output']}]" for i in case["lanes"]]
    refs = [f"lane_{i}.sampled[{n % 8}]" for i in ((0, 1, 14) if n < 8 else (1, 14))]
    controls = [f"monitor.{part}[{i}]" for part in ("hi", "lo") for i in range(7)] + [
        "edges[3]",
        "edges[7]",
    ]
    return target, refs, controls


def source(task, fetch=False):
    name = LAYOUTS[task]
    base, files = monitor.inspect(name, fetch)
    signed = monitor.validated()[name]
    require(all(signed[k] == v for k, v in base.items()), "source mismatch")
    return circuit.inputs(
        base,
        files["submission/" + TOP + ".v"],
        files["submission/" + TOP + ".nom.spef"],
        signed,
    )


def closed(files, case):
    roots = [wire for group in labels(case) for wire in group]
    require(files[0]["gds_sha256"] == case["gds_sha256"], "wrong circuit")
    net = Circuit(files, roots, network=circuit.Johnson, expected=400)
    require(
        set(roots) <= net.state.keys()
        and len(net.state) == case["registers"]
        and all(".sampled[" not in w or w in roots for w in net.state),
        "unexpected register set",
    )
    return net


def check_inputs(text, net, case, corner, which, meta):
    p = (
        Decimal(8000)
        if which in ("wide", "initial")
        else Decimal(case["corner"][corner]["period_ps"])
    )
    require(
        decks.command(prime.retime(text, True), net, case, corner, which) == p,
        "bad preamble",
    )
    ports = decks.ports(text, net)
    require(
        prime.shape(ports.pop("clk"), p, False)
        == {"initial_level": 0, "rises": 2, "falls": 2},
        "trigger",
    )
    a, b, x, y = case["stimulus"]
    # Validate every PWL switch, not just the values at clock edges.
    supply = Decimal({"ff": "1.32", "tt": "1.20", "ss": "1.08"}[corner])
    for pin, points in ports.items():
        if pin == "ena":
            expect = [1] * 7
        elif pin == "rst_n":
            expect = [0] + [1] * 6
        else:
            cmd = pin.startswith("uio_in")
            index = int(pin[-2])
            vals = [0, 32, 64, 96, 128, 176, 208] if cmd else [0, a, b, x, y, 0, 0]
            expect = [(k >> index) & 1 for k in vals]
        desired = [(0, expect[0] * supply)]
        for t, old, new in zip(
            [5000, 15000, 25000, 35000, 45000, 65000],
            expect[:-1],
            expect[1:],
            strict=True,
        ):
            if old != new:
                desired.extend([(t - 25, old * supply), (t + 25, new * supply)])
        require(desired == points, "drive changed on " + pin)
    step = 4 if which == "fine" else 8
    (tran,) = re.findall(r"(?m)^tran (.*)$", text)
    (save,) = re.findall(r"(?m)^save (.*)$", text)
    (record,) = re.findall(r"(?m)^wrdata raw.dat (.*)$", text)
    require(
        tran == f"{step}p {meta['stop_ps']}p 0 {step}p"
        and meta["step_ps"] == step
        and Decimal(meta["period_ps"]) == p
        and meta["stop_ps"] >= Decimal(79000) + p * Decimal("1.5")
        and save == record
        and len(set(save.split())) == len(meta["columns"]) == 2 * case["registers"] + 5
        and text.count(".nodeset ") == (case["registers"] if which == "initial" else 0),
        "changed integration controls",
    )


def prepare(net, case, c, s):
    opts = {"roots": labels(case), "registers": case["registers"]}
    text, meta = simulate.setup(net, case, case["arm"], c, s, capture=opts)
    text = prime.retime(text).replace(
        "comparison of a subtraction bit", f"stored bit of {case['task']}"
    )
    meta.update(
        plan=PLAN, task=case["task"], output=case["output"], preparation_high_ps=1000
    )
    check_inputs(text, net, case, c, s, meta)
    return (
        text,
        meta,
        {
            "deck": digest(text.encode()),
            "model": digest(formatted(meta)),
            "columns": digest(formatted(meta["columns"])),
            "state": digest(formatted(meta["registers"])),
            "period_ps": meta["period_ps"],
            "cells": meta["cells"],
            "calls": meta["transistor_calls"],
            "nodes": meta["nodes"],
            "ports": meta["ports"],
        },
    )


def build(fetch=False):
    verify()
    fixed = forecast()
    frozen = {}
    limits = {}
    for task, name in LAYOUTS.items():
        files = source(task, fetch)
        limits[task] = prime.clock_limits(False, name)
        for arm in ARMS:
            k = task + "_" + arm
            case = fixed[k]
            net = closed(files, case)
            for c in VIEWS:
                require(
                    set(net.state) <= limits[task][c]["pulse_width_ps"].keys(),
                    "missing pulse width",
                )
                for s in CONDITIONS:
                    _, meta, record = prepare(net, case, c, s)
                    frozen[f"{k}/{c}/{s}"] = record
                print(
                    k,
                    c,
                    "period",
                    case["corner"][c]["period_ps"],
                    "ps. Expected",
                    case["corner"][c]["bits"]["stored"],
                    "cells",
                    meta["cells"],
                    "registers",
                    len(net.state),
                    flush=True,
                )
    require(
        len(frozen) == len({row["deck"] for row in frozen.values()}) == 48, "lost panel"
    )
    return {
        "plan": PLAN,
        "source": RESULT,
        "limits": limits,
        "forecasts": fixed,
        "inputs": frozen,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


def fixed():
    body = REGISTRY.read_bytes()
    require(digest(body) == LOCK, "input lock changed")
    data = json.loads(body)
    require(
        data["plan"] == PLAN
        and data["source"] == RESULT
        and data["forecasts"] == forecast()
        and data["approved"] is data["physical"] is False
        and data["decision"] == "HOLD"
        and set(data["inputs"])
        == {f"{k}/{c}/{s}" for k in PROGRAMS for c in VIEWS for s in CONDITIONS},
        "panel content",
    )
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    body = formatted(build(args.fetch))
    if args.write:
        with REGISTRY.open("xb") as f:
            f.write(body)
    require(REGISTRY.read_bytes() == body, "changed simulator input")
    print("48 independent controls", digest(body))
