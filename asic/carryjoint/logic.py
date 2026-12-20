"""Verify the full repeated state transition before and after placement."""

import argparse
import re
import shutil
import subprocess
from pathlib import Path

from asic.carryline import proof as reference
from asic.carryspan import proof as smaller
from asic.carryspan.logic import simulate
from asic.offset.logic import MAP
from asic.offset.proof import LIB
from characterization.library import verify
from manufacturing.records import digest, formatted, require

from . import stage

REPORTS = stage.ROOT / "build/carryline-reports"


class Isolated(reference.Network):
    def structure(self):
        return smaller.isolated_topology(self, 256)


def prove(text, mode):
    require(mode in stage.MODES, "wrong mode")
    result = reference.prove(text, mode, parser=Isolated, isolated=True)
    require(
        result["registers"] == 334
        and result["outputs"] == 24
        and result["free"] == 353
        and len(result["mutants"]) == 9
        and result["topology"]["tap_indices"] == list(stage.TAPS),
        "proof coverage",
    )
    return result


def mapped(mode, base):
    stage.write(mode, base)
    shutil.copyfile(LIB, base / "typ.lib")
    (base / "map.ys").write_text(MAP)
    subprocess.run(
        ["yosys", "-ql", "map.log", "map.ys"], cwd=base, check=True, timeout=1800
    )
    log = (base / "map.log").read_text()
    (area,) = re.findall(r"Chip area for module .*?:\s+([0-9.]+)", log)
    relation = prove((base / "mapped.v").read_text(), mode)
    print(
        mode,
        "mapped",
        len(relation["mutants"]),
        "mutants",
        relation["nodes"],
        "nodes",
        area,
        "um2",
        flush=True,
    )
    return relation, float(area)


def run(mode, base, out, routed=None):
    relation, area = mapped(mode, base)
    tests = []
    inputs = [
        ("src/project.v", "alias"),
        ("src/project.v", "cells"),
        ("mapped.v", "mapped"),
    ]
    result = {
        "schema": "sv-joint-logic-1",
        "mode": mode,
        "physical": False,
        "approved": False,
        "manifest": digest(stage.LOCK.read_bytes()),
        "liberty": digest(LIB.read_bytes()),
        "program": digest(MAP.encode()),
        "relation": relation,
        "mapped_um2": area,
        "tests": tests,
    }
    if routed is not None:
        result["routed"] = prove(routed.decode(), mode)
        (base / "routed.v").write_bytes(routed)
        inputs.append(("routed.v", "routed"))
    for src, name in inputs:
        row = simulate(base, src, name, name == "alias", signature=stage.SIGNATURE)
        tests.append(row)
        print(mode, name, row["result"], flush=True)
    require(
        tests[2]["source"] == relation["net"]
        and (routed is None or tests[3]["source"] == result["routed"]["net"]),
        "wrong tested net",
    )
    out.mkdir(parents=True, exist_ok=True)
    with (out / (mode + "-logic.json")).open("xb") as f:
        f.write(formatted(result))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=stage.MODES)
    cli.add_argument("--base", type=Path, default=stage.ROOT / "build/joint-logic")
    cli.add_argument("--out", type=Path, default=REPORTS)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--route", action="store_true")
    cli.add_argument("--density", choices=("64", "60"), default="64")
    args = cli.parse_args()
    verify(args.fetch)
    pair = stage.MODES[:2] if args.density == "64" else stage.MODES[2:]
    for which in [args.mode] if args.mode else pair:
        try:
            raw = None
            if args.route:
                from . import delivery

                raw = delivery.gates(which, args.fetch)
            run(which, args.base / which, args.out, raw)
        except Exception as exc:
            print(
                "::error title=Joint proof::",
                which,
                " ".join(str(exc).split())[-450:],
                flush=True,
            )
            raise
