"""Regenerate the routed whole-register checks, then isolate data and mask launches."""

import json
import re
import shutil
import subprocess
from decimal import Decimal

from asic.accumulator.timing import assumptions
from asic.deployment.witness import as_fs
from benchmark.product.sources import ROOT, need, put, sha
from characterization.toggle.run import library
from manufacturing.comparison import CORNERS

from . import proof

PERIOD = 20_000_000
CONDITIONS = ("reg", "held", "data", "mask")


def command(raw):
    original = (
        (ROOT / "manufacturing/extra.tcl").read_text().split("if {$::env(SV_PHASE)")[0]
    )
    need(original.endswith("}\n") and "reg_$kind.json" in original, "timing template")
    regs = {i: n for n, (i, _) in proof.register_map(raw.decode()).items()}
    need(all(re.fullmatch(r"\w+", n) for n in regs.values()), "non-portable instance")
    lines = [original, *assumptions(), "set_case_analysis 1 [get_ports {ui_in*}]"]
    for field, indices in (("body", range(96)), ("mask", range(96, 112))):
        pins = " ".join(regs[i] + "/CLK" for i in indices)
        lines += [
            "set " + field + " [get_pins {" + pins + "}]",
            "if {[llength $"
            + field
            + "] != "
            + str(len(indices))
            + '} { error "launch bank" }',
        ]
    pins = " ".join(regs[i] + "/D" for i in range(96))
    lines += [
        "set captures [get_pins {" + pins + "}]",
        'if {[llength $captures] != 96} { error "capture bank" }',
        "foreach kind {max min} {",
    ]
    for name, start, stop in (
        ("held", "[all_registers -clock_pins]", "[all_registers -data_pins]"),
        ("data", "$body", "$captures"),
        ("mask", "$mask", "$captures"),
    ):
        lines += [
            "    report_checks -path_delay $kind -from "
            + start
            + " -to "
            + stop
            + " -group_path_count 4096 -endpoint_path_count 1 -digits 8 -format json > "
            + name
            + "_$kind.json"
        ]
    return "\n".join([*lines, "}", 'puts "PRODUCT_DONE"', ""])


def parse(report):
    return json.loads(report, parse_float=Decimal)["checks"]


def bit_rows(table, regs, name, kind):
    need(name in CONDITIONS and kind in ("max", "min"), "timing phase")
    saved = {}
    for row in table:
        q = row["startpoint"]
        d = row["endpoint"]
        need(
            row["path_type"] == kind
            and row["type"] == "check"
            and row["source_clock_edge"] == row["target_clock_edge"] == "rise"
            and row["source_clock"] == row["target_clock"] == "clk"
            and q.endswith("/Q")
            and d.endswith("/D"),
            "timing ports",
        )
        a, b = [regs[k[:-2]][0] for k in (q, d)]
        need(b not in saved, "repeated endpoint")
        slack = as_fs(row["slack"])
        need(0 < slack < 25000000, "timing did not close")
        if name == "data":
            need(a // 16 == b // 16 and b < 96, "foreign launch")
        elif name == "mask":
            need(b < 96 and a == 96 + b % 16, "wrong mask bit")
        elif b < 96:
            need(a // 16 == b // 16 or a == 96 + b % 16, "foreign word")
        else:
            need(a == b or (a >= 120 and b >= 120), "foreign control")
        saved[b] = {
            "start": a,
            "slack_fs": slack,
            "fs": PERIOD - slack if kind == "max" else slack,
        }
    if name == "reg":
        need(set(saved) == set(range(124)), "whole-register check incomplete")
    elif name == "held":
        # Echo and count[0] are constant. Other held bits may be pruned.
        need(
            set(range(96)) | {116, 117, 118, 119, 121, 122} <= set(saved),
            "held control missing",
        )
    else:
        need(set(saved) == set(range(96)), "incomplete phase " + name)
    return {str(k): v for k, v in sorted(saved.items())}


def electrical(raw, reports):
    for k in ("limits", "setup", "fanout"):
        need(not reports[k + ".rpt"].strip(), "electrical exception " + k)
    need(
        "slack (MET)" in reports["pulse.rpt"]
        and "VIOLATED" not in reports["pulse.rpt"],
        "pulse",
    )
    notes = reports["annotation.rpt"].strip().splitlines()
    missing = [q.strip() for q in notes[1:-1]]
    need(
        notes[0] == f"Found {len(missing)} unannotated drivers."
        and notes[-1] == "Found 0 partially unannotated drivers."
        and all(
            re.fullmatch(r"clkload\d+/[XY]", p)
            and re.search(
                r"\b" + p.split("/")[0] + r"\s+\(\.A\([^)]+\)\);", raw.decode()
            )
            for p in missing
        ),
        "lost parasitics",
    )
    return sorted(missing)


def inspect(raw, reports):
    regs = proof.register_map(raw.decode())
    missing = electrical(raw, reports)
    periods = {}
    for name in CONDITIONS:
        for k in ("max", "min"):
            label = name + "_" + k
            periods[label] = bit_rows(parse(reports[label + ".json"]), regs, name, k)
    for k in ("max", "min"):
        for i in map(str, range(96)):
            least = min(periods[q + "_" + k][i]["slack_fs"] for q in ("data", "mask"))
            need(
                abs(least - periods["held_" + k][i]["slack_fs"]) <= 2,
                "held launch decomposition",
            )
    control = {j: v["fs"] for j, v in periods["held_max"].items() if int(j) >= 112}
    stable = {j: v["fs"] for j, v in periods["held_max"].items() if 96 <= int(j) < 112}
    result = {
        "registers": len(regs),
        "unused_clock_loads": missing,
        "control_fs": control,
        "ceiling_fs": max(control.values()),
        "mask_hold_fs": stable,
        "minimum_slack_fs": {
            k: min(r["slack_fs"] for r in v.values()) for k, v in periods.items()
        },
        "all_registers": periods,
        "recipe": sha(command(raw).encode()),
    }
    for name in ("data", "mask"):
        body = periods[name + "_max"]
        result[name + "_fs"] = {
            str(lane): max(body[str(16 * lane + i)]["fs"] for i in range(16))
            for lane in range(6)
        }
    return result


def run(sta, reference, path):
    report, net, sdc, spef, _ = reference
    need(
        [sha(k) for k in (net, sdc, spef)]
        == [report[k] for k in ("netlist", "sdc_sha256", "spef_sha256")],
        "unexpected timing inputs",
    )
    result = {}
    for k in CORNERS:
        dest = path / k
        dest.mkdir(parents=True, exist_ok=False)
        for name, payload in (
            ("chip.v", net),
            ("chip.sdc", sdc),
            ("chip.spef", spef),
            ("query.tcl", command(net).encode()),
        ):
            put(dest / name, payload)
        shutil.copyfile(library(k), dest / "cells.lib")
        proc = subprocess.run(
            [sta, "-no_init", "-no_splash", "-exit", "query.tcl"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            cwd=dest,
            text=True,
            timeout=600,
            check=False,
        )
        put(dest / "trace.log", proc.stdout.encode())
        need(
            proc.returncode == 0
            and "Error:" not in proc.stdout
            and "Warning:" not in proc.stdout
            and "REGISTER_CENSUS 124" in proc.stdout
            and "PRODUCT_DONE" in proc.stdout,
            proc.stdout[-900:],
        )
        reports = {
            p.name: p.read_text()
            for p in dest.iterdir()
            if p.suffix in (".json", ".rpt")
        }
        result[k] = {
            "summary": inspect(net, reports),
            "reports": reports,
            "library": sha(library(k).read_bytes()),
            "console": proc.stdout,
        }
    return result
