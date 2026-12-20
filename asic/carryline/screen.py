"""Reproduce the footprint decision from the two independent mapped circuits."""

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path

from asic.offset import logic, proof
from benchmark.trace import bitproof
from characterization.library import verify
from manufacturing.records import formatted

from . import stage
from .stage import digest, require

PATH = stage.HERE / "area.json"
LIMIT = 0.8 * 63400.6


def compute(root, existing=False):
    require(stage.manifest() == stage.LOCK.read_bytes(), "wrong study source")
    words, bits = bitproof.verify({"cin-32": stage.programs()})
    require((words, bits) == (4, 128), "different program count")
    rows = {}
    for name in ("carryline", "carryflip"):
        where = root / name
        if not existing:
            stage.write(name, where)
            shutil.copyfile(proof.LIB, where / "typ.lib")
            (where / "map.ys").write_text(logic.MAP)
            subprocess.run(
                ["yosys", "-ql", "map.log", "map.ys"],
                cwd=where,
                check=True,
                timeout=2400,
            )
        source = stage.rtl(name)
        require(
            (where / "src/project.v").read_text() == source
            and (where / "map.ys").read_text() == logic.MAP
            and (where / "typ.lib").read_bytes() == proof.LIB.read_bytes(),
            "different screen inputs",
        )
        log = (where / "map.log").read_text()
        (area,) = re.findall(r"Chip area for module .*?:\s+([0-9.]+)", log)
        (tool,) = set(re.findall(r"(?m)^Yosys [^\n]*", log))
        mapped = (where / "mapped.v").read_text()
        cells = sorted(re.findall(r"\bsg13cmos5l_dlygate4sd3_1\s+(\w+)", mapped))
        require(
            cells == [f"delay_{j:03d}" for j in range(1, 126)]
            and mapped.count("sg13cmos5l_buf_16 carry_branch ") == 1
            and len(proof.DFF.findall(mapped)) == 334,
            "unexpected structure",
        )
        rows[name] = {
            "source": digest(source.encode()),
            "net": digest(mapped.encode()),
            "flops": 334,
            "delay_cells": 125,
            "branch_buffers": 1,
            "area_um2": float(area),
            "tool": tool,
        }
    return {
        "schema": "sv-carry-screen-1",
        "plan": stage.PLAN,
        "registered": digest(stage.LOCK.read_bytes()),
        "liberty": digest(proof.LIB.read_bytes()),
        "map": digest(logic.MAP.encode()),
        "two_tiles_um2": 63400.6,
        "ceiling_um2": LIMIT,
        "physical": False,
        "approved": False,
        "layouts": rows,
        "first_pair": "1x2"
        if max(x["area_um2"] for x in rows.values()) <= LIMIT
        else "2x2",
    }


def validate(item):
    require(
        item["schema"] == "sv-carry-screen-1"
        and item["physical"] is item["approved"] is False
        and item["plan"] == stage.PLAN
        and item["registered"]
        == digest(stage.manifest())
        == digest(stage.LOCK.read_bytes())
        and item["ceiling_um2"] == LIMIT
        and digest(logic.MAP.encode()) == item["map"]
        and item["two_tiles_um2"] == 63400.6,
        "study source or area rule changed",
    )
    require(set(item["layouts"]) == {"carryline", "carryflip"}, "missing layout")
    for mode, row in item["layouts"].items():
        require(
            row["source"] == digest(stage.rtl(mode).encode())
            and row["flops"] == 334
            and row["branch_buffers"] == 1
            and row["delay_cells"] == 125
            and 0 < row["area_um2"] < 131700
            and re.fullmatch("[a-f0-9]{64}", row["net"]),
            "wrong circuit or units",
        )
    small = all(row["area_um2"] <= LIMIT for row in item["layouts"].values())
    require(
        item["first_pair"] == ("1x2" if small else "2x2"), "wrong footprint decision"
    )
    return item["first_pair"]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--record", type=Path, help=argparse.SUPPRESS)
    action.add_argument("--repeat", type=Path, help="new directory for mapping")
    opt = cli.parse_args()
    if opt.record or opt.repeat:
        verify()
        measured = compute(opt.record or opt.repeat, bool(opt.record))
        if opt.record:
            with PATH.open("xb") as output:
                output.write(formatted(measured))
        if opt.repeat:
            with (opt.repeat / "repeated.json").open("xb") as output:
                output.write(formatted(measured))
            print("Local comparison", measured)
            require(
                validate(measured) == validate(json.loads(PATH.read_bytes())),
                "different first footprint",
            )
    print("First pair", validate(json.loads(PATH.read_bytes())))
