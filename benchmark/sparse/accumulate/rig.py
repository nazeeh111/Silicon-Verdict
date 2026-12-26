"""Collect new word sums through the existing fixed input banks and clock tree."""

import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark.product import asic, io
from benchmark.product.sources import put

from .. import engine, lock, reports, rtl
from ..fanout import audit, recipe
from ..program import BUILD, HERE, canonical, need, sha
from . import frame as F

FRAME_SHA = "ad5e88d0260a94a75c5e7526b53938c97dc3323e098e3490efc7e984a9549f78"


def prove(folder, q, m, net):
    registered = net != "dut.v"
    put(folder / "oracle.v", F.oracle(q, m, registered).encode())
    put(
        folder / "proof.ys",
        rtl.proof(net, engine.library(folder) if registered else None).encode(),
    )
    io.run(folder, ["yosys", "-s", "proof.ys"], "proof.log")


def simulate(folder, p, m, text):
    q = p + 1
    put(folder / "dut.v", text.encode())
    put(folder / "trial.sv", rtl.testbench(q, m).encode())
    put(folder / "vectors.hex", F.mixed(q, m).encode())
    put(folder / "inputs.txt", (sha(folder / "vectors.hex") + "\n").encode())
    io.run(
        folder,
        ["iverilog", "-g2012", "-s", "trial", "-o", "sim.vvp", "dut.v", "trial.sv"],
        "compile.log",
    )
    log = io.run(folder, ["vvp", "sim.vvp"], "simulate.log")
    need(log.splitlines().count("PASS 4096 mixed words") == 1, "simulation incomplete")
    prove(folder, q, m, "dut.v")
    reports.proof(
        {"logic/" + k: v for k, v in engine.contents(folder).items()},
        "logic/",
        q,
        m,
        oracle=F.oracle,
    )


def collect(folder, p, m, text, record, script):
    q = p + 1
    put(folder / "dut.v", text.encode())
    put(folder / "wrapper.v", rtl.wrapper(q).encode())
    put(folder / "map.ys", engine.mapping(engine.library(folder)).encode())
    asic.tool(folder, ["yosys", "-s", "map.ys"], "map.log")
    if record is None:
        prove(folder, q, m, "net.v")
        engine.sta(folder, "net.v", "tt")
        return
    need(
        sha(folder / "net.v") == record["map"]
        and lock.digest(text) == record["source"],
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
            BYTES=3 + q,
            SCRIPT=HERE,
        )
        prove(arm, q, m, "routed.v")
        for corner in asic.LIBS:
            engine.sta(arm, "routed.v", corner)


def inspect(phase, job, files):
    p, m, text = F.jobs(phase)[job]
    q = p + 1
    need(files["dut.v"] == text, "unknown RTL")
    base = {"p": p, "mask": m, "source": lock.digest(text)}
    if phase == "map":
        row = reports.mapped(
            files, q, m, oracle=F.oracle, mixed=F.mixed, reference=F.golden
        )
        need(
            row["logic"]["frame"] == F.inputs()[0]["inputs"][str(q)]["frame"],
            "transition order",
        )
        return {**base, **row}
    need(files["tree.tcl"] == recipe.script(), "wrong tree")
    sides = {}
    for side in engine.SIDES:
        view = reports.placed(files, side, q, m, oracle=F.oracle)
        view["clock"] = audit.tree(files, side, q)
        sides[side] = view
    return {
        **base,
        "map": lock.digest(files["net.v"]),
        "sides": sides,
        "issues": [s + "-" + k for s in sides for k in sides[s]["issues"]],
    }


def identity(phase, forecast):
    tools = engine.toolchain(phase)
    tools.update(
        study=F.PLAN,
        accumulators=sha(F.FRAME),
        clock=lock.digest(recipe.script()),
        code={
            s: sha(F.HERE / s)
            for s in ("frame.py", "rig.py", "../reports.py", "../vectors.py", "run.sh")
        },
        predictions=sha(F.PREDICTION) if forecast is not None else None,
    )
    return tools


def run(phase):
    asic.flow.pdk(False)
    forecast = None
    script = None
    if phase != "map":
        from . import forecast as frozen

        forecast = frozen.check()
        script = recipe.install("route" + str("abc".index(phase) + 1))
    out = engine.RECORDS
    out.mkdir(exist_ok=False, parents=True)
    put(out / "tools.json", canonical(identity(phase, forecast)))
    for idx, (job, (p, m, text)) in enumerate(F.jobs(phase).items()):
        with TemporaryDirectory(dir=BUILD, prefix="sum-") as temp:
            folder = Path(temp)
            error = None
            try:
                prior = None if forecast is None else forecast["screen"][job]
                collect(folder, p, m, text, prior, script)
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                error = str(exc)
            payload = engine.contents(folder)
            if phase == "map":
                logic = engine.contents(BUILD / "logic" / job)
                payload.update({"logic/" + k: v for k, v in logic.items()})
            else:
                payload["tree.tcl"] = script.read_text()
            meta = {"input": lock.digest(text), "error": error}
            file = out / (job + ".json")
            put(file, io.encode(phase, job, meta, payload))
            need(
                io.decode(phase, job, file.read_bytes()) == (meta, payload),
                "round trip",
            )
            if error:
                print(job, error, flush=True)
                continue
            row = inspect(phase, job, payload)
            print(idx, job, json.dumps(row.get("issues", [])), flush=True)
    need(len(list(out.glob("*.json"))) == 1 + len(F.jobs(phase)), "lost job")


def main():
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("simulate", "map", "a", "b", "c", "examples"))
    opt = cli.parse_args()
    need(sha(F.FRAME) == FRAME_SHA, "population not frozen")
    if opt.stage == "examples":
        sparse = F.inputs()[0]["labels"]["a1m0"]["sparse"]
        for label in ("a2m5-twolevel", sparse, "a0m7-balanced"):
            p, m, text = F.jobs("map")[label]
            with TemporaryDirectory() as tmp:
                simulate(Path(tmp), p, m, text)
            print(
                label,
                "4096 mixed inputs and full SAT with a top-bit control",
                flush=True,
            )
    elif opt.stage == "simulate":
        for i, (label, (p, m, text)) in enumerate(F.jobs("map").items()):
            folder = BUILD / "logic" / label
            folder.mkdir(parents=True)
            simulate(folder, p, m, text)
            if i % 20 == 0:
                print(i, label, "RTL replayed", flush=True)
    else:
        run(opt.stage)


if __name__ == "__main__":
    main()
