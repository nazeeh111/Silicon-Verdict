"""Simulate only the pins of the actual designs and both published bitstreams."""

import argparse
import gzip
import os
import re
import shutil
import subprocess
from pathlib import Path

import packets as p

import build as flow
from bench.model import digest, dumps, require, sha

TOP = "sv_icebreaker"
NAMES = ("mask", "base", "exchange")


def invoke(folder, *args, data=None, timeout=3600):
    return subprocess.run(
        args,
        cwd=folder,
        check=True,
        input=data,
        timeout=timeout,
        stdout=subprocess.PIPE,
        env={**os.environ, "LC_ALL": "C"},
    ).stdout


def compile_model(folder, paths):
    version = invoke(folder, "verilator", "-V").decode("utf-8")
    candidates = [
        Path(v.strip()) / "include"
        for v in re.findall(r"^\s*VERILATOR_ROOT\s*=\s*(.+)$", version, re.MULTILINE)
    ]
    include = next(d for d in reversed(candidates) if (d / "verilated.h").is_file())
    invoke(folder, "verilator", "--cc", "--top-module", TOP, "--Mdir", "obj", *paths)
    # Verilator's GNU Make driver rejects project paths with spaces.
    # Compile generated C++ with explicit arguments and the same runtime.
    tool = os.environ.get("CXX", "c++")
    flags = [
        "-O1",
        "-std=c++20",
        "-pthread",
        "-DVL_TIME_CONTEXT",
        "-Iobj",
        f"-I{include}",
        f"-I{include / 'vltstd'}",
    ]
    runtime = []
    for name in ("verilated", "verilated_threads"):
        path = folder.parent / (name + ".o")
        if not path.exists():
            invoke(folder, tool, *flags, "-c", include / (name + ".cpp"), "-o", path)
        runtime.append(path)
    files = sorted((folder / "obj").glob("*.cpp"))
    require(files, "missing design sources")
    # A single translation unit avoids repeated setup for generated headers.
    (folder / "combined.cpp").write_text(
        "".join(f'#include "obj/{k.name}"\n' for k in files)
    )
    invoke(folder, tool, *flags, "pins.cpp", "combined.cpp", *runtime, "-o", "trial")
    return version.splitlines()[0], invoke(
        folder, tool, "--version"
    ).decode().splitlines()[0]


def simulate(root, key, variant, rtl):
    dest = root / f"{key}-{variant}"
    dest.mkdir(exist_ok=False)
    shutil.copyfile(p.HERE / "pins.cpp", dest / "pins.cpp")
    arch = {}
    sources = []
    if variant == "rtl":
        (dest / "logic.v").write_bytes(rtl)
        sources = ["logic.v", "uart.v", "product.v" if key == "mask" else "snapshot.v"]
        for k in sources[1:]:
            shutil.copyfile(p.FPGA / k, dest / k)
    else:
        original = p.board(key, variant)
        shutil.copyfile(original, dest / "packed.bin")
        shutil.copyfile(p.FPGA / "icebreaker.pcf", dest / "board.pcf")
        invoke(dest, "iceunpack", "packed.bin", "unpacked.asc")
        invoke(dest, "icepack", "unpacked.asc", "repacked.bin")
        require(sha(dest / "repacked.bin") == sha(original), "round trip")
        data = invoke(
            dest,
            "icebox_vlog",
            "-s",
            "-d",
            "sg48",
            "-p",
            "board.pcf",
            "-n",
            TOP,
            "unpacked.asc",
        )
        net = dest / "decoded.v"
        net.write_bytes(data)
        sources = [flow.compatible_netlist(net).name]
        arch = {"image": sha(original), "pcf": sha(dest / "board.pcf")}
    inputs = p.commands(key)
    (dest / "commands.txt").write_bytes(inputs)
    print("Compile", key, variant, len(inputs.splitlines()), flush=True)
    verilator, compiler = compile_model(dest, sources)
    print("Drive", key, variant, flush=True)
    trace = invoke(dest, "./trial", data=inputs)
    with (dest / "cycles.txt").open("xb") as f:
        f.write(trace)
    with (dest / "cycles.txt.gz").open("xb") as f:
        f.write(gzip.compress(trace, compresslevel=9, mtime=0))
    row = p.read(key, trace)
    binding = {
        "key": key,
        "subject": variant,
        "inputs": {k: sha(dest / k) for k in [*sources, "pins.cpp"]},
        "tools": {"verilator": verilator, "cxx": compiler},
        "schema": "sv-register-trace-1",
        "menu": p.catalog.PIN,
        "stimulus": digest(inputs),
        "trace": digest(trace),
        "evidence": "fpga_simulation",
        "board_observations": 0,
        "physical": False,
        "approved": False,
        **arch,
    }
    (dest / "receipt.json").write_text(dumps(binding) + "\n")
    print(key, variant, binding["trace"], row["snapshot_bytes"], flush=True)
    return trace


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--layout", choices=NAMES, action="append")
    cli.add_argument("--variant", choices=p.VARIANTS, action="append")
    args = cli.parse_args()
    root = args.folder.resolve()
    root.mkdir(parents=True, exist_ok=False)
    for key in args.layout or NAMES:
        if key == "mask":
            design = p.product_read.product.product_logic.source()
        else:
            with p.matched_audit.matched.bound() as (_, files):
                design = files[key]["src/project.v"]
        reference = None
        for variant in args.variant or p.VARIANTS:
            trace = simulate(root, key, variant, design)
            require(reference is None or reference == trace, "different pin response")
            reference = trace


if __name__ == "__main__":
    main()
