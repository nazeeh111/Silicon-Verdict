"""Check all register endpoints of the counterbalanced experimental layouts with OpenSTA."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
import re
import math

from library import CMOS, HERE, LIB, verify
from macro import CHIP, inventory, standard_cells
from guard import strict, require_checks, fingerprint
from replay import digest
from timing import REG
import shuttle

RECORDS = HERE / "results"
BASE = CHIP.parent / "opensta"


def verilog(design):
    """Consume the placement's actual tie and clock topology, including all fanout."""
    lines = [
        "module sv1_route_study(ui_in,uo_out,uio_in,uio_out,uio_oe,ena,clk,rst_n);",
        "input [7:0] ui_in, uio_in;",
        "input ena, clk, rst_n;",
        "output [7:0] uo_out, uio_out, uio_oe;",
    ]
    io = {n: port for port, n in design["io"].items()}
    signals = {w for c in design["instances"].values() for w in c["pins"].values()}
    if len(io) != 43 or len(signals) != 2636 or not set(io) <= signals:
        raise ValueError("unexpected endpoint count")
    lines.extend(f"wire n{n};" for n in sorted(signals - set(io)))
    for instance, cell in sorted(design["instances"].items()):
        args = [f".{p}({io.get(w, 'n' + str(w))})" for p, w in cell["pins"].items()]
        lines.append(cell["type"] + " " + instance + "(" + ",".join(args) + ");")
    return "\n".join(lines + ["endmodule", ""])


def groups(design):
    original = standard_cells()
    drivers = inventory(original)
    names = design["names"]
    labels = {}

    def mark(name, group):
        bits = original["netnames"][name]["bits"]
        if len(bits) != 8:
            raise ValueError("malformed register group " + name)
        for bit in bits:
            ff = drivers[bit]
            ins = names[ff]
            if ins in labels or original["cells"][ff]["type"] != REG:
                raise ValueError("merged or missing register " + name)
            if design["instances"][ins]["pins"]["Q"] != bit:
                raise ValueError("placement net mismatch")
            labels[ins] = group

    for n in range(15):
        mark(f"lane_{n}.sampled", f"capture_{n:02d}")
        mark(f"lane_{n}.a_q", f"launch_{n:02d}")
        if n:
            mark(f"lane_{n}.b_q", f"launch_{n:02d}")
    for reg in ("a0", "b0", "a1", "b1"):
        mark(reg, "inputs")
    mark("edges", "counter")
    if len(labels) != 392:
        raise ValueError("incomplete register census")
    return labels


def prepare(label):
    d = CHIP / label
    receipt = strict((d / "integrity.json").read_text())
    require_checks(receipt, fingerprint(d))
    if receipt["inputs"] != strict((RECORDS / (label + ".json")).read_text())["inputs"]:
        raise ValueError("unknown realization")
    if digest(d / "study.spef") != strict((RECORDS / "spef.json").read_text())[label]:
        raise ValueError("changed RC network")
    design = strict((d / "design.json").read_text())
    destination = BASE / label
    destination.mkdir(exist_ok=True, parents=True)
    (destination / "study.v").write_text(verilog(design))
    (destination / "registers.json").write_text(
        json.dumps(groups(design), sort_keys=True) + "\n"
    )
    shutil.copyfile(d / "study.spef", destination / "study.spef")
    print(label, digest(destination / "study.v"), flush=True)
    return destination


def censor(period, limit, hold, pulse, clean):
    if (
        not all(math.isfinite(v) for v in (period, limit, hold, pulse))
        or min(period, limit) <= 0
    ):
        raise ValueError("invalid constraint")
    causes = []
    if limit >= period:
        causes.append("control_or_reference_can_fail_first")
    if hold < 0:
        causes.append("short_path")
    if pulse <= 0:
        causes.append("pulse")
    if clean is not True:
        causes.append("quality")
    return causes


def summary(folder, labels):
    # JSON reports are in SI units. Establish parseable coverage before ranking.
    def read(name, kind):
        records = strict((folder / (name + "_" + kind + ".json")).read_text())["checks"]
        out = {}
        for r in records:
            k = r["endpoint"]
            if k in out or r["path_type"] != kind or not math.isfinite(r["slack"]):
                raise ValueError("bad timing record " + k)
            out[k] = r
        return out

    def margin(row, kind):
        slack = row["slack"] * 1e12
        return 20000 - slack if kind == "max" else slack

    def name(k):
        if not k.endswith("/D") or k[:-2] not in labels:
            raise ValueError("unrecognized endpoint " + k)
        return labels[k[:-2]]

    costs = {}
    worst_all = {}
    for kind in ("max", "min"):
        table = read("reg", kind)
        actual = set(table)
        expected = {n + "/D" for n in labels}
        if actual != expected:
            raise ValueError(
                f"register coverage {len(actual)}/{len(expected)} missing={sorted(expected - actual)[:6]} extra={sorted(actual - expected)[:6]}"
            )
        pick = max if kind == "max" else min
        all_paths = read("all", kind)
        if not expected <= set(all_paths):
            raise ValueError("missing all-path endpoints")
        worst_all[kind] = round(pick(margin(r, kind) for r in all_paths.values()), 3)
        for k, r in table.items():
            klass = name(k)
            result = costs.setdefault(klass, {})
            value = margin(r, kind)
            if not -10000 < value < 50000:
                raise ValueError("timing outside expected units")
            result[kind] = pick(result.get(kind, value), value)
    for item in costs.values():
        for k, v in list(item.items()):
            item[k] = round(v, 3)
    # Static sequence feeds both edges from the same input regs. Charging the
    # preload and idle paths to the short pair is deliberately conservative.
    controls = [
        k
        for k in costs
        if not k.startswith("capture_")
        or k in {"capture_00", "capture_01", "capture_14"}
    ]
    limiting = max(controls, key=lambda k: costs[k]["max"])
    pulse = (folder / "pulse.rpt").read_text()
    annotated = (folder / "annotation.rpt").read_text()
    violations = (folder / "limits.rpt").read_text()
    setup = (folder / "setup.rpt").read_text()
    print(
        "annotation",
        annotated[:250],
        "pulse",
        pulse[:520],
        "limits",
        violations[:250],
        "setup",
        setup[:250],
    )
    return dict(
        census=len(labels),
        reg_paths_ps=dict(sorted(costs.items())),
        constrained_worst_ps=worst_all,
        slowest_reference=limiting,
        min_hold_ps=min(v["min"] for v in costs.values()),
        diagnostics={
            n: digest(folder / (n + ".rpt"))
            for n in ("annotation", "pulse", "limits", "setup")
        },
        signoff=False,
    )


def run(executable, source, dest, corner, top="sv1_route_study"):
    dest.mkdir(exist_ok=True, parents=True)
    for name in ["study.v", "study.spef"]:
        shutil.copyfile(source / name, dest / name)
    if top == shuttle.TOP:
        shutil.copyfile(source / "design.sdc", dest / "design.sdc")
    lib = CMOS / "lib" / LIB[corner].name.replace("sg13g2", "sg13cmos5l")
    shutil.copyfile(lib, dest / "cells.lib")
    shutil.copyfile(HERE / "sta.tcl", dest / "sta.tcl")
    proc = subprocess.run(
        [executable, "-no_init", "-no_splash", "-exit", "sta.tcl"],
        cwd=dest,
        env={**os.environ, "SV_TOP": top},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=300,
    )
    (dest / "sta.log").write_text(proc.stdout)
    print(proc.stdout[:1800], proc.stdout[-240:], flush=True)
    if (
        proc.returncode
        or "SV_REPORTS_COMPLETE" not in proc.stdout
        or "Error:" in proc.stdout
    ):
        raise ValueError("OpenSTA run incomplete")
    return proc.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sta", type=Path)
    parser.add_argument(
        "--layout", choices=["paired", "swapped", "shuttle", "all"], default="all"
    )
    args = parser.parse_args()
    verify()
    for label in (
        ["shuttle", "paired", "swapped"] if args.layout == "all" else [args.layout]
    ):
        source = shuttle.stage(BASE / label) if label == "shuttle" else prepare(label)
        top = shuttle.TOP if label == "shuttle" else "sv1_route_study"
        if args.sta is None:
            continue
        labels = strict((source / "registers.json").read_text())
        for corner in LIB:
            d = source / corner
            output = run(str(args.sta.resolve()), source, d, corner, top)
            if "SV_REGISTERS 392" not in output:
                raise ValueError("OpenSTA register census")
            data = summary(d, labels)
            text = json.dumps(
                {"layout": label, "corner": corner, **data}, sort_keys=True
            )
            (d / "summary.json").write_text(text + "\n")
            print("STA_RECEIPT", text, flush=True)


if __name__ == "__main__":
    main()
