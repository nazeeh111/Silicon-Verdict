"""Standalone mapping, structural readback and state proofs for the carryline panels."""

import argparse
import json
import subprocess

from characterization.library import CMOS, verify
from manufacturing.records import formatted

from . import delivery, proof, screen, stage
from .stage import ROOT, digest, require

OUTPUT = ROOT / "build/carryline-logic"
REPORTS = ROOT / "build/carryline-reports"


def simulate(dest, source, kind, logic=False):
    arg = (
        ["-DSV_CARRY_LOGIC"]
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


def run(mode, fetch, screen_result):
    require(mode in stage.MODES, "layout identity")
    work = OUTPUT / mode
    if mode in delivery.RUNS:
        stage.write(mode, work)
    simulations = [
        simulate(work, "src/project.v", "alias", True),
        simulate(work, "src/project.v", "cells"),
    ]
    if mode in delivery.FAILURES:
        net = (work / "mapped.v").read_text()
        state = proof.prove(net, mode)
        info = screen_result["layouts"][mode]
        require(info["net"] == state["net"], "mapped netlist mismatch")
        logic = {"state": state, "layout": info}
        simulations.append(simulate(work, "mapped.v", "mapped"))
    else:
        original = "carryflip" if "flip" in mode else "carryline"
        require(stage.rtl(original) == stage.rtl(mode), "square variant changed logic")
        logic = {"same_source": original}
    report = {
        "mode": mode,
        "schema": "sv-carryline-logic-1",
        "physical": False,
        "approved": False,
        "projects": delivery.LOCK,
        "mapped": logic,
        "simulations": simulations,
        "routed": None,
    }
    if mode in delivery.RUNS:
        layout, raw, *_ = delivery.read(mode, fetch)
        require(
            proof.Network(raw.decode()).structure() == layout["registers"],
            "routed census",
        )
        (work / "routed.v").write_bytes(raw)
        report["routed"] = proof.prove(raw.decode(), mode)
        simulations.append(simulate(work, "routed.v", "routed"))
    with (REPORTS / (mode + "-logic.json")).open("xb") as stream:
        stream.write(formatted(report))
    print(
        "::notice title=Verified carryline logic::",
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
    delivery.fallback()
    mapped = screen.compute(OUTPUT)
    require(
        screen.validate(mapped)
        == screen.validate(json.loads(screen.PATH.read_bytes())),
        "area decision diverged",
    )
    with (REPORTS / "area.json").open("xb") as out:
        out.write(formatted(mapped))
    for target in stage.MODES:
        try:
            run(target, args.fetch, mapped)
        except (
            RuntimeError,
            ValueError,
            KeyError,
            subprocess.SubprocessError,
        ) as error:
            print(
                f"::error title=Carryline logic {target}::"
                + " ".join(str(error).split())[-480:]
            )
            raise
