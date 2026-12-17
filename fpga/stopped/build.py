"""Rebuild a stopped-clock experiment on UP5K and replay the image without a board."""

import argparse
import csv
import json
import os
import re
import subprocess
from collections import Counter
from io import StringIO
from pathlib import Path

from asic.fourway import delivery, stage
from manufacturing.records import digest, formatted, require

from . import protocol as p

HERE = Path(__file__).resolve().parent
TOP = "sv_stopped"
IMAGE = "silicon-verdict-stopped.bin"
FILES = (
    "summary.json",
    "route.json",
    "readback.csv",
    "uart.json",
    "clocks.json",
    IMAGE,
)
PINNAMES = {
    "BURST": 44,
    "CLK": 35,
    "BTN_N": 10,
    "RX": 6,
    "TX": 9,
    "LEDG_N": 37,
    "LEDR_N": 11,
}
SEED = 17


def sources(mode):
    require(
        mode in p.MODES
        and digest(stage.INPUTS.read_bytes()) == delivery.INPUT
        and stage.INPUTS.read_bytes() == formatted(stage.registration()),
        "unknown bank",
    )
    src = (HERE / "session.v").read_text()
    start = "module sv_stopped #(parameter [7:0] LAYOUT=8'hc4)"
    require(src.count(start) == 1, "ambiguous parameter")
    src = src.replace(start, start.replace("c4", f"{p.fw.LAYOUT[mode]:02x}"))
    return {
        "session.v": src.encode(),
        "core.v": stage.rtl(mode).encode(),
        "uart.v": (HERE.parent / "uart.v").read_bytes(),
        **{
            k: (HERE / k).read_bytes()
            for k in ("bank_tb.sv", "pins_tb.sv", "burst.pcf")
        },
    }


def structure(mod):
    ports = mod["ports"]
    require(
        set(ports) == set(PINNAMES)
        and all(
            len(info["bits"]) == 1
            and info["direction"]
            == ("output" if n in ("TX", "LEDR_N", "LEDG_N") else "input")
            for n, info in ports.items()
        ),
        "pin directions",
    )
    pin = {k: v["bits"][0] for k, v in ports.items()}
    clocks = {pin[k]: k for k in ("CLK", "BURST")}
    require(len(clocks) == 2, "collapsed time bases")
    byq = {}
    counts = Counter()
    roles = Counter()
    names = mod["netnames"]

    def nets(key):
        return names[key]["bits"]

    # The mapper can retain a flattened port name or its original net
    # name. Identify monitor registers by output connectivity.
    stamps = [nets(k) for k in ("bank.stamp", "bank.count_step.prior") if k in names]
    require(
        stamps and len(stamps[0]) == 5 and all(b == stamps[0] for b in stamps),
        "ambiguous edge monitor mapping",
    )
    groups = {
        "phase": nets("bank.phase"),
        "total": nets("bank.total"),
        "stamp": stamps[0],
    }
    observed_role = {q: name for name, bits in groups.items() for q in bits}
    require(len(observed_role) == 20, "collapsed pulse monitors")
    fans = Counter()
    for name, cell in mod["cells"].items():
        kind = cell["type"]
        signals = cell["connections"]
        for key, arr in signals.items():
            if cell.get("port_directions", {}).get(key) == "input":
                fans.update(arr)
        if kind in ("$scopeinfo", "SB_CARRY", "SB_LUT4"):
            continue
        require(
            kind.startswith("SB_DFF") and not kind.startswith("SB_DFFN"),
            "unexpected primitive " + kind,
        )
        domain = clocks[signals["C"][0]]
        q = signals["Q"][0]
        require(q not in byq, "multiple writers")
        byq[q] = (domain, signals["D"][0])
        counts[domain] += 1
        if domain == "BURST":
            role = observed_role.get(
                q, "core" if name.startswith("bank.core.") else "outside"
            )
            roles[role] += 1
    require(
        roles == {"core": 124, "phase": 8, "total": 7, "stamp": 5}
        and counts["CLK"] > 200,
        "burst ownership",
    )

    def sync(key):
        require(
            mod["netnames"][key]["attributes"]["async_reg"] == "true",
            "synchronizer attribute",
        )
        return nets(key)

    def chain(x, y, z):
        require(
            len({x, y, z}) == 3
            and byq[y] == ("CLK", x)
            and byq[z] == ("CLK", y)
            and fans[y] == 1,
            "first stage fanout or clock",
        )
        return [x, y, z]

    monitors = nets("bank.phase") + nets("bank.total") + [pin["BURST"]] + stamps[0]
    observed = [
        chain(a, b, c)
        for a, b, c in zip(monitors, sync("bank.meta"), sync("bank.obs"), strict=True)
    ]
    require(
        len(observed) == 21
        and len(set(monitors)) == 21
        and all(byq[n][0] == "BURST" for n in monitors if n != pin["BURST"]),
        "monitor source",
    )
    return {
        "flops": dict(counts),
        "burst": dict(roles),
        "monitor_pairs": observed,
        "async_inputs": {
            "RX": chain(pin["RX"], *sync("receiver.sync")),
            "BTN_N": chain(pin["BTN_N"], *sync("button")),
        },
    }


def timing(report):
    freq = report["fmax"]
    result = {}
    for name in ("CLK", "BURST"):
        key = name + "$SB_IO_IN_$glb_clk"
        item = freq[key]
        require(
            item["constraint"] == 12 and 12 <= item["achieved"] < 500, "nominal timing"
        )
        result[name] = item["achieved"]
    require(len(freq) == 2, "unexpected clock")
    domains = {
        (x["from"].split("$")[0], x["to"].split("$")[0])
        for x in report["critical_paths"]
    }
    require(
        all(
            ("posedge " + x, "posedge " + y) in domains for x in result for y in result
        ),
        "crossing reports missing",
    )
    cells = report["utilization"]["ICESTORM_LC"]
    require(0 < cells["used"] <= cells["available"] == 5280, "usage")
    return {
        "clock_estimates_mhz": result,
        "target_mhz": 12,
        "cells": cells["used"],
        "crossings_timed_as_synchronous": False,
    }


def header(text):
    match = re.search(r"module sv_stopped \(([^;]+)\);", text)
    require(match, "decoded header")
    ports = re.findall(r"(input|output)\s+(\w+)\b", match[1])
    require(len(ports) == 7 and {k for _, k in ports} == set(PINNAMES), "unknown pin")
    decl = "module sv_stopped (" + ", ".join(n for _, n in ports) + ");\n"
    decl += "\n".join(f"{d} {k};" for d, k in ports)
    return text[: match.start()] + decl + text[match.end() :]


def frames(stdout):
    found = []
    for line in stdout.splitlines():
        if line.startswith("FRAME "):
            _, message, reply = line.split()
            found.append([message, reply])
    require(
        "CAUGHT 17 reset edges" in stdout
        and "PASS 9 bursts, 18 frames, idle fault and reset" in stdout
        and len(found) == 18,
        "incomplete pin simulation",
    )
    return found


def pin_oracle(mode):
    return [
        [msg.hex(), res.hex()]
        for _, _, arm, ack, seal, reply, period in p.vectors(mode, "pins")
        for msg, res in ((arm, ack), (seal, reply))
    ]


def readback(mode, replies=None):
    data = StringIO()
    w = csv.writer(data, lineterminator="\n")
    w.writerow(
        [
            "case",
            "operation",
            "programmed_edges",
            "stimulus_period_ps",
            "arm",
            "seal",
            "returned_frame",
        ]
    )
    cases = set()
    stages = 0
    for name, step, tx, _, seal, wanted, width in p.vectors(mode, "all"):
        observed = next(replies) if replies is not None else wanted
        require(observed == wanted, "different scan " + name)
        cases.add(name)
        stages += 1
        w.writerow(
            [name, step.op, step.count, width, tx.hex(), seal.hex(), observed.hex()]
        )
    require(len(cases) == 1031 and stages == 4139, "control census")
    if replies is not None:
        require(next(replies, None) is None, "unaccounted response")
    return data.getvalue().encode("ascii")


def build(mode):
    work = Path("build/stopped-work") / mode
    out = Path("build/stopped") / mode
    work.mkdir(parents=True, exist_ok=False)
    out.mkdir(parents=True, exist_ok=False)
    (work / "home").mkdir()
    code = sources(mode)
    for name, raw in code.items():
        (work / name).write_bytes(raw)
    for scope in ("pins", "all"):
        (work / (scope + ".txt")).write_bytes(p.materialize(mode, scope)[0])
    env = {**os.environ, "LC_ALL": "C", "HOME": "home"}

    def run(name, *args, dump=None):
        print(mode, name, flush=True)
        log = work / (name + ".log")
        with log.open("wb") as handle:
            proc = subprocess.run(
                args,
                cwd=work,
                env=env,
                stdout=subprocess.PIPE if dump else handle,
                stderr=handle,
                timeout=5000,
                check=False,
            )
        body = log.read_text(errors="replace")
        require(proc.returncode == 0, name + " failed\n" + body[-1350:])
        if dump:
            (work / dump).write_bytes(proc.stdout)
        return body

    versions = {
        tool: run("version-" + tool, tool, flag).strip().splitlines()[0]
        for tool, flag in (
            ("yosys", "-V"),
            ("nextpnr-ice40", "--version"),
            ("iverilog", "-V"),
            ("vvp", "-V"),
        )
    }
    rtl = ["core.v", "uart.v", "session.v"]
    run("lint", "verilator", "--lint-only", "--top-module", TOP, *rtl)
    run(
        "compile-bank",
        "iverilog",
        "-g2012",
        f"-DMODE=8'h{p.fw.LAYOUT[mode]:02x}",
        "-s",
        "tb_session",
        "-o",
        "bank.vvp",
        *rtl,
        "bank_tb.sv",
    )
    raw = run("verify-bank", "vvp", "-i", "bank.vvp", "+vectors=all.txt")
    require("PASS 4139 stages 16 controls" in raw, "wrong control coverage")
    observed = (bytes.fromhex(x[5:]) for x in raw.splitlines() if x.startswith("READ "))
    (out / "readback.csv").write_bytes(readback(mode, observed))

    def test(label, src):
        run(
            "compile-" + label,
            "iverilog",
            "-g2012",
            "-s",
            "tb_pins",
            "-o",
            label + ".vvp",
            *src,
            "pins_tb.sv",
        )
        return frames(
            run("test-" + label, "vvp", "-i", label + ".vvp", "+vectors=pins.txt")
        )

    expected = pin_oracle(mode)
    original = test("rtl", rtl)
    require(original == expected, "RTL mismatch")
    run(
        "map",
        "yosys",
        "-Q",
        "-p",
        f"read_verilog {' '.join(rtl)}; synth_ice40 -top {TOP} -json mapped.json; check -assert",
    )
    design = json.loads((work / "mapped.json").read_bytes())["modules"][TOP]
    clocks = structure(design)
    (out / "clocks.json").write_bytes(formatted(clocks))
    run(
        "route",
        "nextpnr-ice40",
        "--up5k",
        "--package",
        "sg48",
        "--pcf",
        "burst.pcf",
        "--freq",
        "12",
        "--seed",
        str(SEED),
        "--threads",
        "1",
        "--Werror",
        "--json",
        "mapped.json",
        "--asc",
        "routed.asc",
        "--report",
        "route.json",
    )
    report = json.loads((work / "route.json").read_bytes())
    stats = timing(report)
    (out / "route.json").write_bytes(formatted(report))
    print("ROUTE", stats, flush=True)
    run("pack", "icepack", "routed.asc", IMAGE)
    run("unpack", "iceunpack", IMAGE, "recovered.asc")
    run("repack", "icepack", "recovered.asc", "roundtrip.bin")
    body = (work / IMAGE).read_bytes()
    require(body == (work / "roundtrip.bin").read_bytes(), "bitstream mismatch")
    (out / IMAGE).write_bytes(body)
    run(
        "decode",
        "icebox_vlog",
        "-s",
        "-d",
        "sg48",
        "-p",
        "burst.pcf",
        "-n",
        TOP,
        "recovered.asc",
        dump="image.v",
    )
    (work / "post.v").write_text(header((work / "image.v").read_text()))
    post = test("decoded", ["post.v"])
    require(post == original, "image replay drift")
    (out / "uart.json").write_bytes(formatted({"rtl": original, "decoded": post}))
    summary = {
        "schema": "sv-stopped-2",
        "layout": mode,
        "device_tested": False,
        "physical": False,
        "approved": False,
        "evidence": "fpga_simulation",
        "seed": SEED,
        "files": {
            k: digest((out / k).read_bytes()) for k in FILES if k != "summary.json"
        },
        "sources": {k: digest(v) for k, v in code.items()},
        "implementation": stats,
        "tools": versions,
        "inputs": p.catalog.KEY,
        "cases": 1031,
        "stages": 4139,
        "controls": 16,
        "pin_frames": len(post),
    }
    (out / "summary.json").write_bytes(formatted(summary))
    print("VERIFIED_STOPPED", mode, digest(body), stats, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("layout", choices=p.MODES)
    build(parser.parse_args().layout)
