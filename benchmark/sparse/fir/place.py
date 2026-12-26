"""Route a frozen filter. Check the two OpenROAD supply declarations before projection.

This is a new producer after the first two routed jobs stopped at the
logic export. The registered map driver and all forecast code stay intact.
The original Verilog is passed to Yosys, OpenSTA and the circuit checker.
"""

import argparse
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark.product import asic, io
from benchmark.product.sources import put

from .. import engine, lock, rtl
from ..fanout import recipe
from ..program import BUILD, HERE, canonical, need, sha
from . import domain, forecast, proof, rig
from . import frame as F

VERSION = "dd5dc5d0aa30ea2dba0dafffe2994a4ec00a0f23"
FREEZE = "c49bf6db51a23c71b87a44ad0e760de58932548ee1bdf9bc4fed626b87fb3f45"
PREDICTION = "1ae9f89119cb75fe74d57514ba963819444fc02c6850d07072d33f332314caa4"
SIGNALS = ("x", "y", "clk", "rstn")
RAILS = ("VDD", "VSS")
NAME = "supply-check.json"


def frozen():
    need(
        sha(forecast.SEAL) == FREEZE and sha(F.PREDICTION) == PREDICTION,
        "unpublished decisions",
    )
    return forecast.check()


def producer():
    return {
        "registered": VERSION,
        "freeze": FREEZE,
        "prediction": PREDICTION,
        "source": {
            p: sha(F.HERE / p) for p in ("place.py", "place.sh", "../program.py")
        },
    }


def separate(net, ports, used):
    """Require unused scalars in the logical export. Power still exists in the layout."""
    need(set(ports) == set(SIGNALS + RAILS), "other boundary")
    ids = set()
    for supply in RAILS:
        data = ports[supply]
        need(
            data["direction"] == "inout"
            and len(data["bits"]) == 1
            and data.get("upto", 0) == data.get("offset", 0) == 0,
            "expected one scalar power port",
        )
        n = data["bits"][0]
        need(
            type(n) is int
            and n >= 2
            and n not in ids
            and n not in used
            and all(n not in ports[k]["bits"] for k in SIGNALS),
            "supply participates in logic",
        )
        ids.add(n)
        # A declaration plus its listing in the header. A use in a .A,
        # .Q or .CLK expression (even if optimized away) is disallowed.
        need(
            net.count(supply) == 2
            and len(re.findall(r"(?m)^\s*inout\s+" + supply + r"\s*;\s*$", net)) == 1,
            "supply reference",
        )
    compact = {k: ports[k] for k in SIGNALS}
    return compact


def project(net, top):
    ports = top["ports"]
    used = {
        bit
        for cell in top["cells"].values()
        for pin in cell["connections"].values()
        for bit in pin
    }
    reduced = separate(net, ports, used)
    view = domain.export({**top, "ports": reduced}, True)
    return view, {"rails": {k: ports[k] for k in RAILS}, "subject": lock.digest(net)}


def graph(folder, i, v):
    code = proof.script("routed.v", engine.library(folder), F.coefficients(i, v))
    put(folder / "proof.ys", code.encode())
    io.run(folder, ["yosys", "-s", "proof.ys"], "proof.log", timeout=150)
    full = folder / "untrimmed.raw"
    top = json.loads(full.read_bytes())["modules"]["wrapper"]
    view, note = project((folder / "routed.v").read_text(), top)
    record = {
        "network": view,
        "subject": sha(folder / "routed.v"),
        "recipe": sha(folder / "proof.ys"),
    }
    need(record["subject"] == note["subject"], "netlist encoding")
    put(folder / "circuit.json", canonical(record))
    put(folder / NAME, canonical(note))
    full.unlink()


def verify_side(data, side):
    prefix = side + "/"
    record = json.loads(data[prefix + "circuit.json"])
    view = record["network"]
    note = json.loads(data[prefix + NAME])
    used = {n for cell in view["cells"] for n in cell[1:]}
    net = data[prefix + "routed.v"]
    need(
        set(note["rails"]) == set(RAILS)
        and record["subject"] == note["subject"] == lock.digest(net),
        "wrong route or supply list",
    )
    signals = {k: {"bits": bits} for k, bits in view["ports"].items()}
    actual = separate(net, {**signals, **note["rails"]}, used)
    need(actual == signals, "unexpected logical ports")
    return note


def inspect(phase, j, files, prior):
    need(json.loads(files["producer.json"]) == producer(), "unknown port reader")
    for side in engine.SIDES:
        verify_side(files, side)
    row = rig.inspect(phase, j, files)
    need(
        row["source"] == prior["source"]
        and row["map"] == prior["map"]
        and all(
            view["domain"]["truth"] == prior["domain"]["mapped"]["truth"]
            for view in row["sides"].values()
        ),
        "changed released design",
    )
    return row


def collect(folder, i, v, text, prior, script):
    put(folder / "dut.v", text.encode())
    put(folder / "wrapper.v", rtl.wrapper(0).encode())
    put(folder / "map.ys", engine.mapping(engine.library(folder)).encode())
    asic.tool(folder, ["yosys", "-s", "map.ys"], "map.log")
    need(
        sha(folder / "net.v") == prior["map"] and prior["source"] == lock.digest(text),
        "changed mapped input",
    )
    for side in engine.SIDES:
        arm = folder / side
        arm.mkdir()
        asic.tool(
            arm,
            ["openroad", "-no_init", "-threads", "1", "-exit", str(script)],
            "route.log",
            MIRROR=side,
            BYTES=3,
            SCRIPT=HERE,
        )
        graph(arm, i, v)
        for corner in asic.LIBS:
            engine.sta(arm, "routed.v", corner)


def run(phase):
    asic.flow.pdk(False)
    book = frozen()
    script = recipe.install("route0")
    out = engine.RECORDS
    out.mkdir(exist_ok=False, parents=True)
    put(out / "tools.json", canonical(rig.identity(phase, engine.toolchain(phase))))
    tally = 0
    for index, (label, (i, v, text)) in enumerate(F.jobs(phase).items()):
        prior = book["screen"][label]
        with TemporaryDirectory(dir=BUILD, prefix="filter-") as tmp:
            folder = Path(tmp)
            error = None
            try:
                collect(folder, i, v, text, prior, script)
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                error = str(exc)
            files = engine.contents(folder)
            files["tree.tcl"] = script.read_text()
            files["producer.json"] = canonical(producer()).decode()
            meta = {"input": lock.digest(text), "error": error}
            target = out / (label + ".json")
            blob = io.encode(phase, label, meta, files)
            put(target, blob)
            tally += len(blob)
            need(
                io.decode(phase, label, target.read_bytes()) == (meta, files),
                "partial archive",
            )
            if error:
                print(label, error, flush=True)
                continue
            row = inspect(phase, label, files, prior)
            print(index, label, row["issues"], tally, "bytes", flush=True)
    need(
        len(list(out.glob("*.json"))) == len(F.jobs(phase)) + 1,
        "partial placement batch",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=F.ROUTES)
    run(cli.parse_args().phase)
