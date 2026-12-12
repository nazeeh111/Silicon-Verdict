"""Run the routed shuttle netlist against the independent board-interface oracle."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from library import ROOT, CMOS, verify
from shuttle import SHUTTLE, TOP, validate


def simulate(n):
    verify()
    validate()
    folder = ROOT / "build/sg13/shuttle-sim"
    folder.mkdir(exist_ok=True, parents=True)
    inputs = [
        CMOS / "verilog" / ("sg13cmos5l_" + name + ".v") for name in ("udp", "stdcell")
    ]
    inputs += [SHUTTLE / "submission" / (TOP + ".v"), ROOT / "test/tb.sv"]
    hashes = lambda: {
        f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in inputs
    }
    before = hashes()
    subprocess.run(
        ["iverilog", "-g2012", "-s", "tb", "-o", "run.vvp", *inputs],
        cwd=folder,
        check=True,
        timeout=300,
    )
    result = subprocess.run(
        ["vvp", "run.vvp", f"+n={n}"],
        cwd=folder,
        timeout=3600,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    (folder / "simulation.log").write_text(result.stdout)
    print(result.stdout[-1024:])
    if (
        result.returncode
        or before != hashes()
        or f"PASS trials={n + 20} checks={(n + 20) * 55}"
        not in result.stdout.splitlines()
    ):
        raise ValueError("failed, stale or incomplete GL trials")
    receipt = dict(
        domain="shuttle_gate_zero_delay",
        hardware=False,
        trials=n + 20,
        checks=(n + 20) * 55,
        inputs=before,
    )
    text = json.dumps(receipt, sort_keys=True)
    (folder / "receipt.json").write_text(text + "\n")
    print("SIM_RECEIPT", text, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--exhaustive", action="store_true")
    simulate(65536 if p.parse_args().exhaustive else 256)
