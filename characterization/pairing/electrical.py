"""SPICE fixture specified independently of the prediction code.

This module has no access to predicted rankings or to the workload partition.
For each pair of launch times it evaluates the complete set of carry inputs and
both physical netlists. Independent ideal supplies are metered cell by cell.
"""

import argparse
import itertools
import json
from math import fsum
from pathlib import Path

from .inputs import DEFAULT, check, digest, inputs
from .models import library
from .spice import METHODS, integral, run_card, solve, trace, verify_meter

V = 1.8
T0 = 500e-12
T1 = 5900e-12
EDGES = (720, 360, 180, 90, 45, 15)
RUNS = [(1000, 1000)] + [
    (1000 + x * gap, 1000 + y * gap)
    for gap in EDGES
    for x, y in ((1, 1), (0, 1), (1, 0))
]
GATES = {
    "sop": (
        ("g", "and2", "a", "b"),
        ("p", "or2", "a", "b"),
        ("j", "and2", "p", "k"),
        ("y", "or2", "g", "j"),
    ),
    "pos": (
        ("g", "and2", "a", "b"),
        ("p", "or2", "a", "b"),
        ("j", "or2", "g", "k"),
        ("y", "and2", "p", "j"),
    ),
}
OUTPUTS = "gpjy"


def rail(style, carry):
    return style + str(carry)


def pulse(start, level):
    lo, hi = ("0", "1.8") if level == 0 else ("1.8", "0")
    return (
        f"PWL(0 {lo} {start}p {lo} {start + 80}p {hi} 4000p {hi} 4080p {lo} 6000p {lo})"
    )


def netlist(a, b, method, devices):
    lines = [
        "Clock-free carry trial",
        devices,
        "va a 0 " + pulse(a, 0),
        "vb b 0 " + pulse(b, 1),
        "vk0 k0 0 0",
        "vk1 k1 0 1.8",
    ]
    signals = ["v(a)", "v(b)", "v(k0)", "v(k1)"]
    meters = {}
    for k in (0, 1):
        for style, rows in GATES.items():
            tag = rail(style, k)
            lines.append(f"v{tag} {tag} 0 1.8")
            signals.append(f"i(v{tag})")
            meters[tag] = (style, k)
            wiring = {"a": "a", "b": "b", "k": f"k{k}"}
            for out, gate, x, z in rows:
                leg = tag + out
                far = "n" + leg
                near = far if out == "y" else "d" + leg
                supply = "s" + leg
                lines.append(f"v{leg} {tag} {supply} 0")
                lines.append(
                    f"x{leg} {wiring[x]} {wiring[z]} 0 0 {supply} {supply} {near} sky130_fd_sc_hd__{gate}_1"
                )
                if out == "y":
                    lines.append(f"cl{leg} {far} 0 8f")
                else:
                    lines.extend(
                        [
                            f"ra{leg} {near} {far} 60",
                            f"ca{leg} {near} 0 1.5f",
                            f"cb{leg} {far} 0 1.5f",
                        ]
                    )
                    signals.append(f"v({near})")
                signals.extend([f"v({far})", f"i(v{leg})"])
                wiring[out] = far
    lines.append(run_card(method, signals, meters))
    return "\n".join(lines), signals, meters


def settle(t, values, target, tag):
    # Check a window on each side of the return, not a single interpolated point.
    for start, stop in ((500, 910), (3500, 3950), (5500, 5900)):
        samples = [v for u, v in zip(t, values) if start * 1e-12 <= u <= stop * 1e-12]
        check(
            len(samples) > 80 and max(abs(v - target) for v in samples) < 0.003 * V,
            ("Unsettled", tag, start, min(samples), max(samples), target),
        )


def launch(t, values, start, reverse):
    for u, v in zip(t, values):
        ps = u * 1e12
        q = min(1, max(0, (ps - start) / 80), max(0, (4080 - ps) / 80))
        check(abs(v / V - (1 - q if reverse else q)) < 1e-7, "Input edges")


def read(method, a, b, deck, signals, meters):
    log, raw, version = solve(deck)
    d, trace_hash = trace(raw, signals, log)
    del raw
    t = d["time"]
    check(
        abs(t[-1] - 6e-9) < 1e-18
        and max(v - u for u, v in itertools.pairwise(t))
        <= float(METHODS[method][2]) * 1.00001e-12,
        "Time endpoints or step",
    )
    launch(t, d["v(a)"], a, False)
    launch(t, d["v(b)"], b, True)
    rows = {}
    for tag, (style, k) in meters.items():
        check(max(abs(v - k * V) for v in d[f"v(k{k})"]) < 1e-9, "Carry source")
        supply = d[f"i(v{tag})"]
        joule = -V * 1e15 * integral(t, supply, T0, T1)
        native = verify_meter(log, tag, joule, V, tolerance=0.002)
        # Check the sense orientation and KCL throughout the adaptive trace.
        legs = [d[f"i(v{tag}{n})"] for n in OUTPUTS]
        check(max(abs(sum(row)) for row in zip(supply, *legs)) < 1e-11, "Rail KCL")
        cells = [V * 1e15 * integral(t, leg, T0, T1) for leg in legs]
        check(abs(fsum(cells) - joule) < 1e-7, "Rail sum")
        check(joule > 0, "Invalid work on closed cycle")
        excursion = []
        for net, target in zip(OUTPUTS, (0, 1, k, k)):
            values = d[f"v(n{tag}{net})"]
            settle(t, values, V * target, tag + net)
            if net != "y":
                settle(t, d[f"v(d{tag}{net})"], V * target, tag + net + "-near")
            excursion.append(
                max(
                    (target - v / V if target else v / V)
                    for u, v in zip(t, values)
                    if 900e-12 <= u < 3500e-12
                )
            )
        rows[tag] = {
            "energy_aJ": round(joule * 1000, 5),
            "native_aJ": round(native * 1000, 5),
            "forward_aJ": round(-V * 1e18 * integral(t, supply, T0, 3.5e-9), 5),
            "cells_aJ": [round(v * 1000, 5) for v in cells],
            "excursion_ppm": [round(x * 1e6) for x in excursion],
        }
    return {
        "method": method,
        "A_ps": a,
        "B_ps": b,
        "ngspice": version,
        "points": len(t),
        "deck_sha256": digest(deck.encode()),
        "data_sha256": trace_hash,
        "readings": rows,
    }


def run(root, method, jobs, full=False):
    files = inputs(DEFAULT)
    lib = library(files, {"and2_1", "or2_1"}, full)
    root.mkdir(parents=True, exist_ok=True)
    for a, b in jobs:
        deck, signals, meters = netlist(a, b, method, lib)
        name = root / f"{method}-{a}-{b}.json"
        if name.exists():
            record = json.loads(name.read_bytes())
            check(
                (record["method"], record["A_ps"], record["B_ps"]) == (method, a, b)
                and record["deck_sha256"] == digest(deck.encode()),
                "Stale job",
            )
            print("already present", name.name, flush=True)
            continue
        record = read(method, a, b, deck, signals, meters)
        with name.open("x") as f:
            json.dump(record, f, sort_keys=True, indent=2, allow_nan=False)
            f.write("\n")
        print(name.name, record["points"], "steps, passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--method", choices=tuple(METHODS), required=True)
    parser.add_argument(
        "--scope", choices=("one", "primary", "rest", "all"), default="all"
    )
    parser.add_argument("--full", action="store_true", help="retain every geometry bin")
    args = parser.parse_args()
    run(
        args.output,
        args.method,
        {"one": RUNS[:1], "primary": RUNS[:4], "rest": RUNS[4:], "all": RUNS}[
            args.scope
        ],
        args.full,
    )
