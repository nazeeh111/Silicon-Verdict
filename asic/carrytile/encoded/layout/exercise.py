"""Exercise a staged scoreboard on a real RTL, mapped, or deliberately faulty DUT."""

import argparse
import subprocess
import tempfile
from pathlib import Path

from manufacturing.records import require

from ...bypass.design import write
from .. import mapping, pins
from . import stage


def check(label, model):
    base, width = stage.split(label)
    files = stage.files(label)
    tb = files["test/tb.sv"]
    symbols = ["-DSV_CARRY_LOGIC"]
    deps = []
    source = files["src/project.v"]
    units = {}
    if model == "mapped":
        original, cmd = pins.compile_inputs(base, width, "mapped", count=2)
        require("-DFUNCTIONAL" in cmd and "-DSIM" in cmd, "cell model")
        symbols = ["-DSIM", "-DFUNCTIONAL"]
        deps = list(pins.CELLS)
        source = original["dut.v"]
        units = {k: original[k] for k in deps}
    if model == "mutant":
        source = mapping.source(base, 8 if width == 0 else 0)
    units.update({"dut.v": source, "tb.sv": tb})
    with tempfile.TemporaryDirectory(prefix="sv-layout-check-") as tmp:
        d = Path(tmp).resolve()
        write(d, units)
        cmd = [
            "iverilog",
            "-g2012",
            "-s",
            "tb",
            "-o",
            "run.vvp",
            *symbols,
            *deps,
            "dut.v",
            "tb.sv",
        ]
        compiled = subprocess.run(
            cmd, cwd=d, capture_output=True, check=False, timeout=600
        )
        require(
            compiled.returncode == 0,
            "scoreboard compilation " + compiled.stderr[-480:].decode(errors="replace"),
        )
        action = subprocess.run(
            ["vvp", "run.vvp"], cwd=d, check=False, capture_output=True, timeout=7200
        )
        output = action.stdout + action.stderr
        require(
            all((d / name).read_bytes() == content for name, content in units.items()),
            "modified source",
        )
        if model == "mutant":
            require(
                action.returncode != 0
                and b"FATAL:" in output
                and b"trial=" in output
                and b"want=" in output
                and stage.SIGNATURE.encode() not in output,
                "accepted or incorrectly rejected changed mask",
            )
            print(label, "width substitution rejected", flush=True)
        else:
            require(
                action.returncode == 0
                and output.splitlines().count(stage.SIGNATURE.encode()) == 1,
                f"{label} {model} {output[-500:]!r}",
            )
            print(label, model, stage.SIGNATURE, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--design", choices=stage.MODES)
    cli.add_argument("--model", choices=("rtl", "mapped", "mutant"))
    args = cli.parse_args()
    for m in (args.design,) if args.design else stage.MODES:
        for kind in (args.model,) if args.model else ("mutant", "rtl", "mapped"):
            check(m, kind)
