"""Evaluate the two paired responses to shared errors on every registered input."""

import argparse
import gzip
import json
import subprocess
from pathlib import Path

from ..shift import gateproof
from . import edges as e
from .edges import HERE, require, sha


def executable(folder):
    folder.mkdir(exist_ok=True, parents=True)
    name = folder / "sum"
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-O3",
            "-Wall",
            "-Wextra",
            "-Werror",
            HERE / "sum.cpp",
            "-o",
            name,
        ],
        timeout=1200,
        check=True,
    )
    return name


def evaluate(mode, exe):
    base, graphs, net = e.pair(mode)
    print(mode, "parameters", base["active"], flush=True)
    terms, stats = e.generate(graphs, net)
    print(mode, "paired keys", len(terms), stats, flush=True)
    planes, _ = gateproof.verify(gateproof.read(), mode, False, transposed=False)
    require(
        sorted(planes) == net[0].names
        and gateproof.gates.key(planes) == base["response"],
        "stimulus",
    )
    meta, source = e.pack(terms, stats, planes)
    print(mode, meta["coefficients"], meta["norms"], flush=True)
    raw = subprocess.check_output([exe], input=source, timeout=12000)
    require(len(raw) == 65536 * e.OUT.size + 32 * len(terms), "incomplete output")
    desc = {
        "mode": mode,
        "plan": e.PLAN,
        "revision": e.REV,
        "inputs": meta,
        "active": base["active"],
        "planes": base["response"],
        "digest": sha(raw),
        "approved": False,
        "physical": False,
        "decision": "HOLD",
    }
    return desc, raw


def write(mode, desc, raw, keep):
    record = HERE / (mode + "-response.json")
    packed = HERE / (mode + "-bounds.bin.gz")
    if keep:
        require(not record.exists() and not packed.exists(), "existing output")
        with record.open("x") as w:
            w.write(json.dumps(desc, sort_keys=True, indent=2) + "\n")
        with packed.open("xb") as w:
            w.write(gzip.compress(raw, compresslevel=3, mtime=0))
    require(
        json.loads(record.read_bytes()) == desc
        and gzip.decompress(packed.read_bytes()) == raw,
        "response drift",
    )
    print(mode, desc["digest"], flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--mode", choices=e.MODES)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    prog = executable(args.out)
    for k in (args.mode,) if args.mode else e.MODES:
        write(k, *evaluate(k, prog), args.record)
