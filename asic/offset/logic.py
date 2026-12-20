"""Standalone mapping, structural readback and state proofs for the offset panels."""

import argparse
import re
import shutil
import subprocess

from characterization.library import CMOS, verify
from manufacturing.records import formatted

from . import delivery, proof, stage
from .census import census
from .stage import ROOT, digest, require

OUTPUT = ROOT / "build/offset-logic"
REPORTS = ROOT / "build/offset-reports"
MAP = """read_liberty -lib -ignore_miss_func typ.lib
read_verilog src/project.v
hierarchy -check -top tt_um_silicon_verdict
synth -flatten -top tt_um_silicon_verdict -noabc
dfflibmap -liberty typ.lib
abc -liberty typ.lib
clean
check -assert
stat -liberty typ.lib
write_verilog -noattr -noexpr mapped.v
"""


def simulate(dest, source, kind, logic=False):
    arg = (
        ["-DSV_OFFSET_LOGIC"]
        if logic
        else [
            "-DFUNCTIONAL",
            "-DSIM",
            *(
                str(CMOS / "verilog" / ("sg13cmos5l_" + name + ".v"))
                for name in ("udp", "stdcell")
            ),
        ]
    )
    target = kind + ".vvp"
    subprocess.run(
        ["iverilog", "-g2012", "-s", "tb", "-o", target, *arg, source, "test/tb.sv"],
        cwd=dest,
        check=True,
        timeout=600,
    )
    res = subprocess.run(
        ["vvp", target],
        cwd=dest,
        check=True,
        text=True,
        capture_output=True,
        timeout=1800,
    )
    require(
        res.stdout.splitlines().count(stage.SIGNATURE) == 1, "missing simulation checks"
    )
    return {
        "file": source,
        "source": digest((dest / source).read_bytes()),
        "kind": kind,
        "functional_alias": logic,
        "result": stage.SIGNATURE,
    }


def mapped(mode, work):
    shutil.copyfile(proof.LIB, work / "typ.lib")
    (work / "map.ys").write_text(MAP)
    subprocess.run(
        ["yosys", "-ql", "map.log", "map.ys"], cwd=work, check=True, timeout=900
    )
    log = (work / "map.log").read_text()
    (area,) = re.findall(r"Chip area for module .*?:\s+([0-9.]+)", log)
    net = (work / "mapped.v").read_text()
    return {
        "area_um2": float(area),
        "state": proof.prove(net, mode, work / "map-proof"),
        "census": census(net),
        "script": digest(MAP.encode()),
    }


def run(mode, fetch):
    require(mode in stage.MODES, "layout identity")
    work = OUTPUT / mode
    stage.stage(mode, work)
    simulations = [
        simulate(work, "src/project.v", "alias", True),
        simulate(work, "src/project.v", "cells"),
    ]
    if mode in ("offset", "offsetswap"):
        logic = mapped(mode, work)
        simulations.append(simulate(work, "mapped.v", "mapped"))
    else:
        original = mode.removesuffix("wide")
        require(stage.rtl(original) == stage.rtl(mode), "wide variant changed logic")
        logic = {"same_source": original}
    report = {
        "mode": mode,
        "schema": "sv-offset-logic-1",
        "physical": False,
        "approved": False,
        "projects": delivery.LOCK,
        "mapped": logic,
        "simulations": simulations,
        "routed": None,
    }
    if mode in delivery.RUNS:
        layout, raw, *_ = delivery.read(mode, fetch)
        require(census(raw.decode()) == layout["registers"], "routed census")
        (work / "routed.v").write_bytes(raw)
        report["routed"] = proof.prove(raw.decode(), mode, work / "route-proof")
        simulations.append(simulate(work, "routed.v", "routed"))
    with (REPORTS / (mode + "-logic.json")).open("xb") as stream:
        stream.write(formatted(report))
    print(
        "::notice title=Verified offset logic::",
        mode,
        len(simulations),
        [v["kind"] for v in simulations],
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    verify(args.fetch)
    REPORTS.mkdir(parents=True, exist_ok=False)
    for target in stage.MODES:
        try:
            run(target, args.fetch)
        except (
            RuntimeError,
            ValueError,
            KeyError,
            subprocess.SubprocessError,
        ) as error:
            print(
                f"::error title=Offset logic {target}::"
                + " ".join(str(error).split())[-480:]
            )
            raise
