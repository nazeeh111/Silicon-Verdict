"""Build and decode the functional offset controller. Never access any device."""

import argparse
import json
import os
import re
import subprocess
from collections import Counter
from pathlib import Path

from asic.offset import delivery, stage
from firmware import offset as wire
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
TOP = "sv_offset_board"
SEED = 17
PINS = {"CLK": 35, "BTN_N": 10, "RX": 6, "TX": 9, "LEDR_N": 11, "LEDG_N": 37}
ARTIFACTS = ("summary.json", "route.json", "frames.json", "controller.bin")


def requests(mode):
    variants = [(a | edge, q, 15) for a, q in stage.trials() for edge in (0, 1)]
    variants.extend(
        (228 | (k >> 6), 79 ^ k, 32 | (k & 15) | ((k & 48) << 2)) for k in range(128)
    )
    corpus = [wire.request(mode, j, *v) for j, v in enumerate(variants)]
    require(len(corpus) == 194 and len(set(corpus)) == 194, "stimuli")
    pins = [corpus[j] for j in [0, 1, 12, 57, 66, 71, 91, 108, 193]]
    return corpus, pins


def sources(mode):
    require(mode in wire.LAYOUTS and digest(stage.freeze()) == delivery.LOCK, "target")
    session = (HERE / "session.v").read_text()
    require(session.count("DESIGN=8'he4") == 2, "assignment")
    session = session.replace("DESIGN=8'he4", f"DESIGN=8'h{wire.LAYOUTS[mode]:02x}")
    return {
        "core.v": stage.rtl(mode).encode(),
        "session.v": session.encode(),
        "uart.v": (HERE.parent / "uart.v").read_bytes(),
        **{
            p: (HERE / p).read_bytes()
            for p in ("offset.pcf", "pins_tb.sv", "bank_tb.sv")
        },
    }


def inspect_top(mod):
    ports = mod["ports"]
    require(
        set(ports) == set(PINS)
        and all(
            len(p["bits"]) == 1
            and p["direction"] == ("input" if k in {"CLK", "BTN_N", "RX"} else "output")
            for k, p in ports.items()
        ),
        "pin directions",
    )
    pins = {k: v["bits"][0] for k, v in ports.items()}
    fan = Counter()
    ff = {}
    for control in mod["cells"].values():
        kind = control["type"]
        connections = control["connections"]
        for p, row in connections.items():
            if control.get("port_directions", {}).get(p) == "input":
                fan.update(row)
        if kind in ("SB_LUT4", "$scopeinfo", "SB_CARRY"):
            continue
        require(
            kind.startswith("SB_DFF")
            and not kind.startswith("SB_DFFN")
            and connections["C"] == [pins["CLK"]],
            "non-global or unexpected clock " + kind,
        )
        q = connections["Q"][0]
        require(q not in ff, "merged drivers")
        ff[q] = connections["D"][0]
    for start, net in (("BTN_N", "key_sync"), ("RX", "receiver.sync")):
        a, b = mod["netnames"][net]["bits"]
        require(
            ff[a] == pins[start] and ff[b] == a and fan[pins[start]] == fan[a] == 1,
            "pad synchronizer " + start,
        )
    return {"clock": "CLK", "registers": len(ff), "synchronizers": 2, "pads": PINS}


def timing(data):
    (clk,) = data["fmax"].values()
    lc = data["utilization"]["ICESTORM_LC"]
    require(
        clk["constraint"] == 12
        and 12 <= clk["achieved"] < 500
        and 0 < lc["used"] <= lc["available"] == 5280,
        "unfitted or slow design",
    )
    return {"clock_estimate_mhz": clk["achieved"], "cells": lc["used"], "clock_mhz": 12}


def header(text):
    match = re.search("module " + TOP + r" \(([^;]+)\);", text)
    require(match, "decoded interface")
    pads = re.findall(r"(input|output)\s+(\w+)\b", match[1])
    require(len(pads) == 6 and {k for _, k in pads} == set(PINS), "unexpected pad")
    decl = "module " + TOP + " (" + ", ".join(k for _, k in pads) + ");\n"
    decl += "\n".join(f"{d} {k};" for d, k in pads)
    return text[: match.start()] + decl + text[match.end() :]


def responses(mode, commands):
    return [[x.hex(), wire.expected(mode, x).hex()] for x in commands]


def parsed(log, expected, signature):
    found = [s.split()[1:] for s in log.splitlines() if s.startswith("FRAME ")]
    require(log.splitlines().count(signature) == 1 and found == expected, "UART replay")
    return found


def build(mode, folder, session_only=False):
    base = folder / "offset-build" / mode
    base.mkdir(parents=True, exist_ok=False)
    home = base / "home"
    home.mkdir()
    code = sources(mode)
    for name, data in code.items():
        (base / name).write_bytes(data)
    corpus, pins = requests(mode)
    for name, msgs in (("frames", corpus), ("pins", pins)):
        (base / (name + ".txt")).write_text(
            "".join(a + " " + b + "\n" for a, b in responses(mode, msgs))
        )

    def run(label, *args, dump=None):
        dest = base / (label + ".log")
        with dest.open("wb") as out:
            task = subprocess.run(
                args,
                env={**os.environ, "HOME": str(home.resolve()), "LC_ALL": "C"},
                cwd=base,
                check=False,
                timeout=6000,
                stdout=out if dump is None else subprocess.PIPE,
                stderr=out if dump else subprocess.STDOUT,
            )
        log = dest.read_text(errors="replace")
        require(task.returncode == 0, label + " " + " ".join(log.split())[-800:])
        if dump:
            (base / dump).write_bytes(task.stdout)
        return log

    rtl = ["-DSV_OFFSET_LOGIC", "core.v", "uart.v", "session.v"]
    run("lint", "verilator", "--lint-only", "--top-module", TOP, *rtl)
    run(
        "compile",
        "iverilog",
        "-g2012",
        f"-DMODE=8'h{wire.LAYOUTS[mode]:02x}",
        "-s",
        "tb_offset_bank",
        "-o",
        "session.vvp",
        *rtl,
        "bank_tb.sv",
    )
    replies = parsed(
        run("session", "vvp", "session.vvp"),
        responses(mode, corpus),
        "PASS session=194 controls=8",
    )
    wire.verify_run(mode, corpus, [bytes.fromhex(b) for _, b in replies])
    print(mode, len(replies), "verified sessions", flush=True)
    if session_only:
        return

    def check(label, sources):
        run(
            "compile-" + label,
            "iverilog",
            "-g2012",
            "-s",
            "tb_offset_pins",
            "-o",
            label + ".vvp",
            *sources,
            "pins_tb.sv",
        )
        return parsed(
            run("test-" + label, "vvp", label + ".vvp"),
            responses(mode, [*pins, pins[-1]]),
            "PASS pins=10 controls=5",
        )

    original = check("rtl", rtl)
    run(
        "map",
        "yosys",
        "-Q",
        "-p",
        f"read_verilog {' '.join(rtl)}; synth_ice40 -top {TOP} -json mapped.json; check -assert",
    )
    clock = inspect_top(json.loads((base / "mapped.json").read_bytes())["modules"][TOP])
    run(
        "route",
        "nextpnr-ice40",
        "--up5k",
        "--package",
        "sg48",
        "--pcf",
        "offset.pcf",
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
    route = json.loads((base / "route.json").read_bytes())
    estimates = timing(route)
    run("pack", "icepack", "routed.asc", "controller.bin")
    run("unpack", "iceunpack", "controller.bin", "decoded.asc")
    run("repack", "icepack", "decoded.asc", "again.bin")
    image = (base / "controller.bin").read_bytes()
    require(
        len(image) > 0 and image == (base / "again.bin").read_bytes(),
        "different repack",
    )
    run(
        "decode",
        "icebox_vlog",
        "-s",
        "-d",
        "sg48",
        "-p",
        "offset.pcf",
        "-n",
        TOP,
        "decoded.asc",
        dump="board.v",
    )
    (base / "post.v").write_text(header((base / "board.v").read_text()))
    decoded = check("decoded", ["post.v"])
    require(decoded == original, "pin bytes changed")
    output = folder / "offset-reports" / mode
    output.mkdir(parents=True, exist_ok=False)
    parts = {
        "controller.bin": image,
        "route.json": formatted(route),
        "frames.json": formatted(
            {"sessions": replies, "logic": original, "decoded": decoded}
        ),
    }
    result = {
        "schema": "sv-offset-image-1",
        "layout": mode,
        "evidence": "fpga_simulation",
        "device_tested": False,
        "timing_measurements": 0,
        "approved": False,
        "files": {key: digest(value) for key, value in parts.items()},
        "sources": {key: digest(value) for key, value in code.items()},
        "top": clock,
        "route": estimates,
        "frames": len(replies),
        "pin_replies_each": len(decoded),
        "session_controls": 8,
        "pin_controls_each": 5,
        "seed": SEED,
    }
    parts["summary.json"] = formatted(result)
    for name, body in parts.items():
        (output / name).write_bytes(body)
    print(
        "::notice title=Functional FPGA replay::",
        mode,
        estimates,
        digest(image),
        flush=True,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=tuple(wire.LAYOUTS))
    cli.add_argument("--session-only", action="store_true")
    cli.add_argument("--base", type=Path, default=Path("build"))
    args = cli.parse_args()
    for version in [args.mode] if args.mode else wire.LAYOUTS:
        try:
            build(version, args.base, args.session_only)
        except Exception as e:
            print("::error title=Offset image::" + " ".join(str(e).split())[-500:])
            raise
