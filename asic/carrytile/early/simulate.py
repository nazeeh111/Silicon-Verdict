"""Exercise a direct connection with the unedited F simulation oracle."""

import argparse
import subprocess
import tempfile
from pathlib import Path

from manufacturing.records import require

from ..bypass.design import write
from ..encoded import pins
from ..encoded.layout import stage as baseline
from . import forecast, mapping, stage


def simulate(mode, model):
    base, _ = stage.split(mode)
    data = stage.files(mode)
    sources = {"tb.sv": data["test/tb.sv"]}
    if model == "rtl":
        sources["dut.v"] = data["src/project.v"]
        flags = ["-DSV_CARRY_LOGIC"]
    else:
        old, _ = pins.compile_inputs(base, 8, "mapped", count=2)
        sources.update({k: old[k] for k in pins.CELLS})
        flags = ["-DSIM", "-DFUNCTIONAL", *pins.CELLS]
        sources["dut.v"] = mapping.recover(mode)[0]
    with tempfile.TemporaryDirectory(prefix="sv-direct-") as scratch:
        root = Path(scratch).resolve()
        write(root, sources)
        cmd = [
            "iverilog",
            "-g2012",
            "-s",
            "tb",
            "-o",
            "run.vvp",
            *flags,
            "dut.v",
            "tb.sv",
        ]
        p = subprocess.run(cmd, cwd=root, capture_output=True, check=False, timeout=900)
        require(
            p.returncode == 0, "compilation " + p.stderr[-260:].decode(errors="replace")
        )
        run = subprocess.run(
            ["vvp", "run.vvp"], cwd=root, capture_output=True, check=False, timeout=3600
        )
        output = run.stdout + run.stderr
        require(
            run.returncode == 0
            and output.splitlines().count(baseline.SIGNATURE.encode()) == 1,
            "simulation " + output[-420:].decode(errors="replace"),
        )
        require(
            all((root / k).read_bytes() == v for k, v in sources.items()),
            "changed simulation input",
        )
    print(mode, model, baseline.SIGNATURE, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--model", choices=("rtl", "mapped"), required=True)
    cli.add_argument("--mode", choices=forecast.MODES)
    opt = cli.parse_args()
    stage.verify()
    for key in [opt.mode] if opt.mode else forecast.MODES:
        simulate(key, opt.model)
