"""Alternate UP5K mapping and passive register identification. Simulation only."""

import argparse
import json
import os
import shutil
import subprocess
from collections import Counter
from pathlib import Path

from ..... import build
from .... import check, control, simulate
from ....check import MODES, formatted, need, sha

HERE = Path(__file__).resolve().parent
FREEZE = "d579386bcdf4a89b8aa1cc84b34f0915c6b82f44"
PROBES = "b2c1071975bea9a158e2311f09c65b40b46af3f067602a835166d182a88650dd"
PLAN = "2a77662a84ab1ceea8418e230606a92ae49f672fece4b2fb591bf4768bb8a43f"
BUILD = "c9f940fcff3261ef1f3df35a4ebde88a98c6f3f1ea5cb3bb97d33dc83f43ff1c"
PROGRAM = "read_verilog core.v uart.v session.v; synth_ice40 -nocarry -top sv_stopped -json mapped.json; check -assert"
ROUTE = [
    "nextpnr-ice40",
    "--up5k",
    "--package",
    "sg48",
    "--pcf",
    "burst.pcf",
    "--freq",
    "12",
    "--seed",
    "17",
    "--threads",
    "1",
    "--Werror",
    "--json",
    "mapped.json",
    "--asc",
    "routed.asc",
    "--report",
    "route.json",
]


def pinned():
    need(sha((HERE.parent / "probes.json").read_bytes()) == PROBES, "clean policies")
    need(
        sha((HERE.parent / "transfer-plan.md").read_bytes()) == PLAN,
        "transfer protocol",
    )
    need(
        sha(Path(build.__file__).read_bytes()) == BUILD and build.SEED == 17,
        "stopped builder",
    )


def put(root, key, data):
    with (root / key).open("xb") as f:
        f.write(data)


def checked(root, label, command, dump=None):
    env = {
        **os.environ,
        # The tool wrapper expands HOME without quotes. Keep it local to cwd.
        "HOME": "home",
        "LC_ALL": "C",
        "PYTHONHASHSEED": "0",
    }
    print(root.name, label, flush=True)
    put(root, label + ".cmd", formatted(command))
    log = root / (label + ".log")
    with log.open("xb") as fp:
        result = subprocess.run(
            command,
            cwd=root,
            check=False,
            env=env,
            stdout=subprocess.PIPE if dump else fp,
            stderr=fp,
            timeout=28800 if label == "observe" else 5400,
        )
    put(root, label + ".status", str(result.returncode).encode() + b"\n")
    if result.returncode != 0:
        raise ValueError(
            "failed " + label + "\n" + log.read_text(errors="replace")[-1200:]
        )
    if dump:
        put(root, dump, result.stdout)
    return log.read_text(errors="replace")


def inputs(mode, source):
    text = source.decode("ascii")
    pads = simulate.locations(text)
    need(check.sites(source) == pads, "burst register identity")
    controls = control.controls(text)
    base = (build.HERE / "pins_tb.sv").read_bytes()
    original = simulate.probe(base, pads)
    vectors = simulate.stimulus(mode)
    expected = check.history(mode, check.programs()[1]["new"])[2]
    need(check.fixture(mode, pads, expected) == (original, vectors), "stimulation")
    fixture = control.insert(original, controls)
    return {
        "pins_tb.sv": fixture,
        "pins.txt": vectors,
        "burst.json": formatted(pads),
        "clock.json": formatted(controls),
    }


def hardware(mode, root):
    pinned()
    src = build.sources(mode)
    root.mkdir(parents=True, exist_ok=False)
    (root / "home").mkdir()
    files = {name: src[name] for name in ("core.v", "uart.v", "session.v", "burst.pcf")}
    for k, v in files.items():
        put(root, k, v)
    versions = {}
    for tool, flag in (
        ("yosys", "-V"),
        ("nextpnr-ice40", "--version"),
        ("iverilog", "-V"),
        ("vvp", "-V"),
        ("verilator", "--version"),
    ):
        version = checked(root, "version-" + tool, [tool, flag]).strip().splitlines()[0]
        expected = {
            "yosys": "Yosys ",
            "nextpnr-ice40": "Next Generation Place and Route",
            "iverilog": "Icarus Verilog version",
            "vvp": "Icarus Verilog runtime version",
            "verilator": "Verilator ",
        }
        need(expected[tool] in version, "unexpected version output for " + tool)
        versions[tool] = {
            "version": version,
            "file": sha(Path(shutil.which(tool)).read_bytes()),
        }
    put(root, "tools.json", formatted(versions))
    checked(
        root,
        "lint",
        [
            "verilator",
            "--lint-only",
            "--top-module",
            build.TOP,
            "core.v",
            "uart.v",
            "session.v",
        ],
    )
    checked(root, "map", ["yosys", "-Q", "-p", PROGRAM])
    design = json.loads((root / "mapped.json").read_bytes())["modules"][build.TOP]
    clocks = build.structure(design)
    counts = Counter(v["type"] for v in design["cells"].values())
    need(
        not counts["SB_CARRY"] and counts["SB_LUT4"] > 0,
        "mapping did not remove carry primitives",
    )
    put(root, "clocks.json", formatted(clocks))
    checked(root, "route", ROUTE)
    route = json.loads((root / "route.json").read_bytes())
    timing = build.timing(route)
    checked(root, "pack", ["icepack", "routed.asc", "image.bin"])
    image, source = decode(root)
    mapping = {
        "mode": mode,
        "freeze": FREEZE,
        "plan": PLAN,
        "probes": PROBES,
        "source": {k: sha(v) for k, v in files.items()},
        "map": PROGRAM,
        "route": ROUTE,
        "cells": dict(counts),
        "timing": timing,
        "clocks": sha(formatted(clocks)),
        "image": sha(image),
        "decoded": sha(source),
        "tools": sha(formatted(versions)),
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }
    put(root, "mapped-record.json", formatted(mapping))
    print(mode, dict(counts), timing, sha(image), flush=True)


def decode(root):
    checked(root, "unpack", ["iceunpack", "image.bin", "recovered.asc"])
    checked(root, "repack", ["icepack", "recovered.asc", "repacked.bin"])
    image = (root / "image.bin").read_bytes()
    need(image and image == (root / "repacked.bin").read_bytes(), "repack")
    checked(
        root,
        "decode",
        [
            "icebox_vlog",
            "-s",
            "-d",
            "sg48",
            "-p",
            "burst.pcf",
            "-n",
            build.TOP,
            "recovered.asc",
        ],
        "image.v",
    )
    source = build.header((root / "image.v").read_text()).encode("ascii")
    need(
        sha(source) not in check.DECODED.values()
        and "/* CARRY" not in source.decode("ascii"),
        "routing change",
    )
    put(root, "post.v", source)
    return image, source


def observe(mode, root):
    pinned()
    source = (root / "post.v").read_bytes()
    data = json.loads((root / "mapped-record.json").read_bytes())
    need(
        data["mode"] == mode
        and data["decoded"] == sha(source)
        and data["freeze"] == FREEZE,
        "wrong mapping",
    )
    for k, v in inputs(mode, source).items():
        put(root, k, v)
    checked(
        root,
        "compile",
        ["iverilog", "-g2012", "-s", "tb_pins", "-o", "check", "post.v", "pins_tb.sv"],
    )
    raw = checked(root, "observe", ["vvp", "-i", "check", "+vectors=pins.txt"])
    observation, arm = control.split(raw)
    held, wire = simulate.read(observation)
    keys = check.bind(mode, check.sites(source), wire, held)
    labels = control.label(control.controls(source.decode("ascii")), arm, wire)
    control.validate_labels(labels)
    files = {
        "held.bin": held,
        "serial.bin": wire,
        "arm.bin": arm,
        "arithmetic.json": formatted(keys),
        "inputs.json": formatted(labels),
    }
    for k, v in files.items():
        put(root, k, v)
    put(
        root,
        "probe-record.json",
        formatted(
            {
                **data,
                "probe": {k: sha(v) for k, v in files.items()},
                "fixture": sha((root / "pins_tb.sv").read_bytes()),
                "stimulus": sha((root / "pins.txt").read_bytes()),
                "log": sha(raw.encode("ascii")),
            }
        ),
    )
    print(
        mode,
        "PIN",
        len(wire),
        "bytes",
        sha(wire),
        len(keys),
        "arithmetic bits, control labels",
        len(labels),
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=MODES)
    ap.add_argument("root", type=Path)
    ap.add_argument("--step", choices=("both", "route", "observe"), default="both")
    args = ap.parse_args()
    if args.step != "observe":
        hardware(args.mode, args.root)
    if args.step != "route":
        observe(args.mode, args.root)


if __name__ == "__main__":
    main()
