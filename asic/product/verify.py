"""Simulate the issued controller, four pulse counts and five deliberate corruptions."""

import argparse
import subprocess
from pathlib import Path

from benchmark.product.sources import dump, need, put, sha
from characterization.library import CMOS, FIVE

from .device import BASE, material

BAD = {
    "bad_input": (0, 1, 0),
    "bad_mask": (12, 1, 0),
    "extra": (15, 167, 163),
    "missing": (15, 161, 163),
    "bad_read": (5, 0, 128),
}
LIBRARIES = ("sg13cmos5l_udp.v", "sg13cmos5l_stdcell.v")


def exercise(out, design, n):
    need(n in (256, 65536), "unsupported count")
    models = [CMOS / "verilog" / k for k in LIBRARIES]
    for f in models:
        need(sha(f.read_bytes()) == FIVE["files"]["verilog/" + f.name], "IHP model")
    tb = (BASE / "tb.sv").read_bytes()
    put(out / "chip.v", design)
    put(out / "tb.sv", tb)
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "tb",
            "-o",
            "design.vvp",
            *models,
            "chip.v",
            "tb.sv",
        ],
        cwd=out,
        check=True,
        timeout=360,
    )
    result = {
        "bench": sha(tb),
        "chip": sha(design),
        "models": {p.name: sha(p.read_bytes()) for p in models},
        "physical": False,
        "approved": False,
        "cases": n,
        "sentinels": 32,
        "reads": 64 * (n + 32),
        "guards": 18,
        "evidence": "functional_cell_simulation",
        "tests": {},
    }
    for flag in [*BAD, "reference"]:
        size = n if flag == "reference" else 0
        proc = subprocess.run(
            ["vvp", "design.vvp", f"+n={size}", "+" + flag],
            cwd=out,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
            timeout=14400,
        )
        text = proc.stdout
        put(out / (flag + ".rpt"), text.encode())
        if flag == "reference":
            wanted = f"PASS trials={n + 32} checks={64 * (n + 32)} guards=18"
            need(
                proc.returncode == 0
                and text.splitlines().count(wanted) == 1
                and "FATAL" not in text,
                "unexpected reply " + text[-300:],
            )
            result["tests"][flag] = wanted
        else:
            addr, got, expected = BAD[flag]
            wanted = f"address {addr:x} got {got:02x} expected {expected:02x}"
            need(
                proc.returncode != 0
                and "FATAL: tb.sv:" in text
                and wanted in text
                and "PASS" not in text,
                "unexpected fault response " + flag + " " + text[-300:],
            )
            result["tests"][flag] = wanted
        print(flag, wanted, flush=True)
    put(out / "score.json", dump(result))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--netlist", type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--full", action="store_true")
    opt = p.parse_args()
    src = opt.netlist.read_bytes() if opt.netlist else material()[0].encode()
    print(exercise(opt.out.resolve(), src, 65536 if opt.full else 256)["reads"])
