"""Repeat mapped and post-route checks alongside a fresh isolated-cell simulation."""

import argparse
import re
import shutil
import subprocess

from asic.offset.logic import MAP
from asic.offset.proof import LIB
from characterization.library import CMOS, verify
from manufacturing.records import formatted

from . import delivery, proof, stage, timing
from .stage import digest, require


def simulate(dest, source, kind, logic=False, *, signature=stage.SIGNATURE):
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
    require(res.stdout.splitlines().count(signature) == 1, "missing simulation checks")
    return {
        "file": source,
        "source": digest((dest / source).read_bytes()),
        "kind": kind,
        "functional_alias": logic,
        "result": signature,
    }


def run(mode, fetch=False):
    dest = stage.ROOT / "build/carryspan-check" / mode
    stage.write(mode, dest)
    shutil.copyfile(LIB, dest / "typ.lib")
    (dest / "map.ys").write_text(MAP)
    subprocess.run(
        ["yosys", "-ql", "map.log", "map.ys"], cwd=dest, check=True, timeout=1800
    )
    log = (dest / "map.log").read_text()
    (area,) = re.findall(r"Chip area for module .*?:\s+([0-9.]+)", log)
    doc, raw, *_ = delivery.read(mode, fetch)
    (dest / "routed.v").write_bytes(raw)
    body = proof.prove((dest / "mapped.v").read_text(), mode)
    tests = [
        simulate(dest, "src/project.v", "alias", True),
        simulate(dest, "src/project.v", "cells"),
        simulate(dest, "mapped.v", "mapped"),
        simulate(dest, "routed.v", "routed"),
    ]
    require(
        body["net"] == tests[2]["source"] and tests[3]["source"] == doc["net_sha256"],
        "unproven gate inputs",
    )
    summary = {
        "schema": "sv-carryspan-logic-1",
        "physical": False,
        "approved": False,
        "programs": delivery.LOCK,
        "map": digest(MAP.encode()),
        "library": digest(LIB.read_bytes()),
        "mapped": body,
        "area_um2": float(area),
        "routed": doc["relation"],
        "gate_sha256": doc["net_sha256"],
        "mode": mode,
        "tests": tests,
    }
    timing.REPORTS.mkdir(parents=True, exist_ok=True)
    with (timing.REPORTS / (mode + "-logic.json")).open("xb") as handle:
        handle.write(formatted(summary))
    print(
        "::notice title=Carryspan logic::",
        mode,
        len(tests),
        stage.SIGNATURE,
        len(body["mutants"]),
        len(doc["relation"]["mutants"]),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    verify(args.fetch)
    for mode in delivery.RUNS:
        run(mode, args.fetch)
