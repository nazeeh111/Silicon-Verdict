"""Measure whole-register, control, local feedback and static mask timing on exact netlists."""

import json
import re
import shutil
import subprocess
from decimal import Decimal

from asic.accumulator.timing import assumptions
from asic.deployment import witness
from asic.product.caseview import electrical
from characterization.toggle.run import library
from manufacturing.comparison import CORNERS

from . import design as d
from . import formal, graph
from .design import digest, require, write

PERIOD = 20000000
KINDS = ("reg", "held", "data", "mask")


def script(raw):
    names = {i: k for k, (i, _) in formal.registers(raw.decode()).items()}
    initial = (
        (d.ROOT / "manufacturing/extra.tcl")
        .read_text()
        .split("if {$::env(SV_PHASE)")[0]
    )
    require(
        initial.endswith("}\n") and "reg_$kind.json" in initial,
        "whole-register template",
    )
    require(
        all(re.fullmatch(r"\w+", k) for k in names.values()),
        "unexpected register names",
    )
    # The external byte may take any value. Launch only on the local common clock.
    lines = [initial, *assumptions()]
    for tag, pin, bits in (
        ("active", "CLK", range(96)),
        ("dst", "D", range(96)),
        ("product", "D", range(64)),
        ("mask", "CLK", range(96, 112)),
    ):
        refs = " ".join(names[i] + "/" + pin for i in bits)
        lines.extend(
            [
                "set " + tag + " [get_pins {" + refs + "}]",
                f'if {{[llength ${tag}] != {len(bits)}}} {{ error "incorrect {tag} set" }}',
            ]
        )
    lines.append("foreach kind {max min} {")
    for query, start, end in (
        ("held", "[all_registers -clock_pins]", "[all_registers -data_pins]"),
        ("data", "$active", "$dst"),
        ("mask", "$mask", "$product"),
    ):
        lines.append(
            "    report_checks -path_delay $kind -from "
            + start
            + " -to "
            + end
            + " -group_path_count 4096 -endpoint_path_count 1 -digits 8 -format json > "
            + query
            + "_$kind.json"
        )
    return "\n".join([*lines, "}", 'puts "MIXED_COMPLETE"', ""])


def bank(j):
    return j < 96


def permitted(a, b, phase):
    if bank(b):
        same = bank(a) and graph.role(a) == graph.role(b)
        mask = b < 64 and a == 96 + b % 16
        if phase == "data":
            return same
        if phase == "mask":
            return mask
        return same or mask
    return phase in ("reg", "held") and (a == b or min(a, b) >= 120)


def paths(group, net, phase, kind):
    results = {}
    for row in group:
        a, b = row["startpoint"], row["endpoint"]
        require(
            a.endswith("/Q")
            and b.endswith("/D")
            and row["type"] == "check"
            and row["path_type"] == kind
            and row["source_clock_edge"] == row["target_clock_edge"] == "rise"
            and row["source_clock"] == row["target_clock"] == "clk",
            "unverified STA path",
        )
        start = net.registers[a[:-2]][0]
        end = net.registers[b[:-2]][0]
        require(
            end not in results and permitted(start, end, phase),
            "foreign or duplicate endpoint",
        )
        slack = witness.as_fs(row["slack"])
        require(0 < slack < 25000000, "nonpositive slack or wrong scale")
        record = {
            "launch": start,
            "slack_fs": slack,
            "fs": PERIOD - slack if kind == "max" else slack,
        }
        if phase == "data" and kind == "max":
            seq = row["source_path"]
            require(
                len(seq) % 2 == 0 and seq[0]["pin"] == a and seq[-1]["pin"] == b,
                "open path",
            )
            for i, (src, dst) in enumerate(zip(seq[::2], seq[1::2], strict=True)):
                x, p = src["pin"].split("/")
                y, q = dst["pin"].split("/")
                require(
                    src["instance"] == x
                    and dst["instance"] == y
                    and net.io.out[x] == p
                    and net.io.out[y] != q
                    and net.io.kind[x] == src["cell"]
                    and net.io.kind[y] == dst["cell"]
                    and net.io.pins[x][p]
                    == net.io.pins[y][q]
                    == src["net"]
                    == dst["net"]
                    and src["sv_transition"] == dst["sv_transition"]
                    and (i == 0 or seq[2 * i - 1]["instance"] == x),
                    "unverified data segment",
                )
            record["stages"] = len(seq) // 2 - 1
            record["pins"] = [s["pin"] for s in seq]
            record["edges"] = [s["sv_transition"] for s in seq]
        results[end] = record
    if phase == "held":
        require(
            set(range(96)) | {116, 117, 118, 119, 121, 122} <= set(results),
            "held coverage",
        )
    else:
        require(
            set(results) == set(range({"reg": 124, "mask": 64, "data": 96}[phase])),
            "phase coverage " + phase,
        )
    return {str(k): v for k, v in results.items()}


def inspect(graph_net, raw, reports):
    missing = electrical(raw, reports)
    tables = {}
    for phase in KINDS:
        for kind in ("max", "min"):
            name = phase + "_" + kind
            checks = json.loads(reports[name + ".json"], parse_float=Decimal)["checks"]
            tables[name] = paths(checks, graph_net, phase, kind)
    for i in range(96):
        for k in ("max", "min"):
            limits = [tables["data_" + k][str(i)]["slack_fs"]]
            if i < 64:
                limits.append(tables["mask_" + k][str(i)]["slack_fs"])
            require(
                abs(tables["held_" + k][str(i)]["slack_fs"] - min(limits)) <= 2,
                "held path mismatch",
            )

    def ceiling(low):
        return max(v["fs"] for j, v in tables["held_max"].items() if int(j) >= low)

    return {
        "clock_loads": missing,
        "script": digest(script(raw).encode()),
        "tables": tables,
        "calibration_fs": ceiling(112),
        "control_fs": ceiling(96),
        "minimum_slack_fs": {
            k: min(row["slack_fs"] for row in v.values()) for k, v in tables.items()
        },
        "period_fs": [
            max(tables["data_max"][str(j)]["fs"] for j in graph.indices(lane))
            for lane in graph.LANES
        ],
    }


def run(sta, parts, folder):
    report, raw, sdc, spef, _ = parts
    require(
        [digest(v) for v in (raw, sdc, spef)]
        == [report[k] for k in ("netlist", "sdc_sha256", "spef_sha256")],
        "netlist binding",
    )
    found = {}
    for c in CORNERS:
        p = folder / c
        p.mkdir(exist_ok=False, parents=True)
        for filename, data in (
            ("chip.v", raw),
            ("chip.sdc", sdc),
            ("chip.spef", spef),
            ("query.tcl", script(raw).encode()),
        ):
            write(p / filename, data)
        shutil.copyfile(library(c), p / "cells.lib")
        proc = subprocess.run(
            [sta, "-no_init", "-no_splash", "-exit", "query.tcl"],
            cwd=p,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
            timeout=600,
        )
        write(p / "run.log", proc.stdout.encode())
        require(
            proc.returncode == 0
            and "Error:" not in proc.stdout
            and "Warning:" not in proc.stdout
            and "REGISTER_CENSUS 124" in proc.stdout
            and "MIXED_COMPLETE" in proc.stdout,
            proc.stdout[-950:],
        )
        found[c] = {
            "files": {
                f.name: f.read_text()
                for f in p.iterdir()
                if f.suffix in (".json", ".rpt")
            },
            "library": digest((p / "cells.lib").read_bytes()),
            "script": digest((p / "query.tcl").read_bytes()),
        }
    return found


def replay(raw, found):
    require(found.keys() == set(CORNERS), "library set")
    engine = graph.Network(raw.decode())
    out = {}
    for c, v in found.items():
        require(
            v["library"] == digest(library(c).read_bytes())
            and v["script"] == digest(script(raw).encode()),
            "STA conditions",
        )
        out[c] = inspect(engine, raw, v["files"])
    return out
