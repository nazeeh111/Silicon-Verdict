"""Replay the actual E pretest step streams on RTL and mapped cells."""

import argparse
import json
import subprocess
import tempfile
import zlib
from pathlib import Path

from asic.carrytile.bypass import design, simulate
from bench.model import digest, require
from characterization.library import CMOS, FIVE

from . import fixture, selector
from . import protocol as p

HOME = Path(__file__).resolve().parent
RECORDS = HOME / "records" / "selector"
MAPS = design.HERE / "records" / "maps"
COUNT = 400
BYTES = COUNT * 108


def panel(layout):
    """One pass of all programs. The sweep changes analog spacing and order."""
    require(layout in selector.MODES, "layout")
    plans = {}
    selections = []
    for corner in ("ff", "tt", "ss"):
        cfg = fixture.settings(layout, energy=False, sample_count=64)
        cfg["corner"] = corner
        plan = p.plan(cfg)
        plans[corner] = digest(p.canonical(plan))
        selected = []
        for event in plan["events"]:
            if event[0] == "guard" and event[3] == 0:
                op = p.action(event, plan)
                selected.append((event, op["steps"], plan))
        require(len(selected) == COUNT and len(plan["events"]) == 3970, "wrong sample")
        selections.extend(selected)
    return plans, selections


def inputs(layout, phase, total):
    pin = layout.split("-", 1)[0]
    if phase == "rtl":
        raw = design.rtl(pin, "matched").encode()
        flags = ["-DSV_CARRY_LOGIC"]
        cells = {}
    else:
        require(phase == "mapped", "phase")
        raw = zlib.decompress((MAPS / pin / "matched.v.z").read_bytes())
        record = json.loads((MAPS / pin / "matched.json").read_bytes())
        require(
            digest(raw) == record["net"]
            and digest(design.rtl(pin, "matched").encode()) == record["source"],
            "mapping",
        )
        flags = ["-DFUNCTIONAL", "-DSIM"]
        cells = {n: FIVE["files"]["verilog/" + n] for n in simulate.CELLS}
    data = {"dut.v": raw, "selector_tb.sv": (HOME / "selector_tb.sv").read_bytes()}
    cmd = [
        "iverilog",
        "-g2012",
        "-s",
        "tb",
        f"-DCOUNT={total}",
        *flags,
        "-o",
        "simulation.vvp",
        *cells,
        "dut.v",
        "selector_tb.sv",
    ]
    return data, cells, cmd


def simulate_one(src, cells, cmd):
    with tempfile.TemporaryDirectory() as t:
        cwd = Path(t).resolve()
        data = dict(src)
        for n, h in cells.items():
            data[n] = (CMOS / "verilog" / n).read_bytes()
            require(digest(data[n]) == h, "cell model")
        design.write(cwd, data)
        simulate.run_tool(cmd, cwd)
        out = simulate.run_tool(["vvp", "simulation.vvp"], cwd)
        require(
            out.splitlines().count(f"PASS shots={3 * COUNT} bytes={3 * BYTES}".encode())
            == 1,
            "simulator stopped",
        )
        require(
            all((cwd / k).read_bytes() == v for k, v in data.items()), "changed inputs"
        )
        return (cwd / "received.bin").read_bytes()


def replay(folder, layout, phase, plans, selected, rerun):
    data, cells, cmd = inputs(layout, phase, len(selected))
    data["program.txt"] = "".join(z[1] for z in selected).encode("ascii")
    directory = folder / layout
    name = phase + ".json"
    archive = phase + ".bin.z"
    if rerun:
        require(
            not (directory / name).exists() and not (directory / archive).exists(),
            "new destination required",
        )
        version = subprocess.run(
            ["vvp", "-V"], capture_output=True, text=True, check=True
        )
        banner = (version.stdout + version.stderr).splitlines()[0]
        raw = simulate_one(data, cells, cmd)
    else:
        banner = json.loads((directory / name).read_bytes())["simulator"]
        d = zlib.decompressobj()
        raw = d.decompress((directory / archive).read_bytes(), 3 * BYTES + 1)
        require(d.eof and not d.unused_data, "trailing or truncated reply")
    require(
        len(raw) == 3 * BYTES and banner.startswith("Icarus Verilog runtime version "),
        "return count or simulator",
    )
    for j, (event, _, plan) in enumerate(selected):
        selector.observe(raw[108 * j : 108 * (j + 1)], event, plan)
    receipt = {
        "schema": "sv-selector-functional-1",
        "layout": layout,
        "phase": phase,
        "simulator": banner,
        "compile": cmd,
        "plans": plans,
        "input_sha256": {**cells, **{k: digest(v) for k, v in data.items()}},
        "shots": len(selected),
        "distinct_programs": len({z[1] for z in selected}),
        "reply_bytes": len(raw),
        "reply_sha256": digest(raw),
        "evidence": "functional_verilog",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }
    if rerun:
        design.write(
            directory, {name: p.canonical(receipt), archive: zlib.compress(raw, 9)}
        )
    require(
        (directory / name).read_bytes() == p.canonical(receipt)
        and zlib.decompress((directory / archive).read_bytes()) == raw,
        "response history",
    )
    print(
        layout,
        phase,
        len(raw),
        "bytes",
        receipt["distinct_programs"],
        "distinct programs",
        receipt["reply_sha256"],
        flush=True,
    )
    return raw


def run(folder, rerun=False):
    if rerun:
        require(
            not folder.exists() and folder.resolve() == folder.absolute(),
            "choose a fresh output",
        )
    for layout in selector.MODES:
        plans, selected = panel(layout)
        a, b = (
            replay(folder, layout, phase, plans, selected, rerun)
            for phase in simulate.PHASES
        )
        require(a == b, "RTL or mapped mismatch")
    print(12 * BYTES, "functional bytes. No time or energy evidence. HOLD.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--simulate", type=Path, help="generate into a new build directory"
    )
    group.add_argument("--check", type=Path, help="verify a separate simulation result")
    opts = parser.parse_args()
    run(opts.simulate or opts.check or RECORDS, opts.simulate is not None)
