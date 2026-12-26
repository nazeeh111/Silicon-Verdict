"""A single traceable flow shared by all compressor jobs."""

import json
import os
import subprocess
import tempfile
from pathlib import Path

from benchmark.product import asic, io
from benchmark.product.sources import put

from . import lock, population, rtl, vectors
from .program import BUILD, HERE, canonical, need, sha

SIDES = ("left", "right")
RECORDS = BUILD / "records"
IMAGE = "ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07"


def library(job):
    return os.path.relpath(asic.LIBS["tt"], job)


def mapping(lib):
    return f"""read_verilog dut.v
hierarchy -check -top dut
proc
flatten
opt_clean
synth -top dut -flatten -noabc
clean
check -assert
write_json simple.json
read_liberty -lib -ignore_miss_func {lib}
abc -liberty {lib}
clean
check -assert
read_verilog wrapper.v
hierarchy -check -top wrapper
flatten
splitnets
opt_clean -purge
check -assert
stat -liberty {lib}
write_verilog -noattr -noexpr net.v
log SV_SPARSE_MAPPED
"""


def simulate(folder, p, mask, text):
    put(folder / "dut.v", text.encode())
    put(folder / "trial.sv", rtl.testbench(p, mask).encode())
    put(folder / "vectors.hex", vectors.hex_file(p, mask).encode())
    put(folder / "inputs.txt", (sha(folder / "vectors.hex") + "\n").encode())
    io.run(
        folder,
        [
            "iverilog",
            "-g2012",
            "-s",
            "trial",
            "-o",
            "compiled.vvp",
            "dut.v",
            "trial.sv",
        ],
        "compile.log",
    )
    result = io.run(folder, ["vvp", "compiled.vvp"], "simulate.log")
    need(
        result.splitlines().count("PASS 4096 mixed words") == 1, "incomplete simulation"
    )


def prove(folder, p, mask, net):
    raw = net == "dut.v"
    put(folder / "oracle.v", rtl.oracle(p, mask, not raw).encode())
    put(folder / "proof.ys", rtl.proof(net, None if raw else library(folder)).encode())
    io.run(folder, ["yosys", "-s", "proof.ys"], "proof.log")


def jobs(phase):
    entries = population.jobs()
    if phase in ("simulate", "map"):
        return entries
    need(phase in tuple(f"route{j}" for j in range(4)), "unknown phase")
    return {k: v for k, v in entries.items() if v[0] == int(phase[-1])}


def layout(folder, p, mask, side, script):
    arm = folder / side
    arm.mkdir()
    asic.tool(
        arm,
        ["openroad", "-no_init", "-threads", "1", "-exit", str(script)],
        "route.log",
        SCRIPT=HERE,
        MIRROR=side,
        BYTES=3 + p,
    )
    prove(arm, p, mask, "routed.v")
    for view in asic.LIBS:
        sta(arm, "routed.v", view)


def sta(folder, net, view):
    stage = "ideal" if net == "net.v" else "extracted"
    asic.tool(
        folder,
        ["sta", "-no_init", "-exit", str(asic.BASE / "read.tcl")],
        "timing-" + view + ".log",
        NET=net,
        LIB=asic.LIBS[view],
        STAGE=stage,
        SCRIPT=HERE,
    )
    for kind in ["max", "min", "setup", "limits"] + (
        [] if stage == "ideal" else ["annotation"]
    ):
        src = folder / (kind + ".rpt")
        target = folder / (view + "-" + src.name)
        need(not target.exists(), "duplicate report")
        src.rename(target)


def build(folder, p, m, text, expected, script):
    put(folder / "dut.v", text.encode())
    put(folder / "wrapper.v", rtl.wrapper(p).encode())
    put(folder / "map.ys", mapping(library(folder)).encode())
    asic.tool(folder, ["yosys", "-s", "map.ys"], "map.log")
    if expected is None:
        prove(folder, p, m, "net.v")
        sta(folder, "net.v", "tt")
        return
    need(sha(folder / "net.v") == expected["map"], "mapper drift")
    for side in SIDES:
        layout(folder, p, m, side, script)


def contents(folder):
    return {
        f.relative_to(folder).as_posix(): f.read_bytes().decode(errors="replace")
        for f in sorted(folder.rglob("*"))
        if f.is_file()
        and f.suffix
        in (".txt", ".ys", ".json", ".log", ".sv", ".v", ".spef", ".def", ".rpt")
    }


def simulate_frame():
    for i, (label, (p, m, text)) in enumerate(jobs("simulate").items()):
        folder = BUILD / "logic" / label
        folder.mkdir(parents=True)
        simulate(folder, p, m, text)
        prove(folder, p, m, "dut.v")
        if not (i % 20):
            print(i, label, "simulated and proved", flush=True)


def toolchain(phase):
    details = {
        "image": IMAGE,
        "frame": sha(lock.FRAME),
        "supplement": sha(population.REPLAY),
        "tcl": sha(HERE / "route.tcl"),
        "sdc": sha(HERE / "design.sdc"),
        "engine": sha(HERE / "engine.py"),
        "timing": sha(asic.BASE / "read.tcl"),
        "rcx": sha(asic.flow.RULES),
        "libraries": {k: sha(v) for k, v in asic.LIBS.items()},
        "phase": phase,
    }
    for task, flag in [("yosys", "-V"), ("sta", "-version"), ("openroad", "-version")]:
        details[task] = subprocess.check_output(
            [task, flag], text=True, stderr=subprocess.STDOUT
        ).strip()
    return details


def run(phase, *, branch=False):
    from . import reports

    asic.flow.pdk(False)
    expected = None
    if phase != "map":
        from . import choices

        expected = choices.read()["screen"]
    RECORDS.mkdir(exist_ok=False, parents=True)
    tools = toolchain(phase)
    script = HERE / "route.tcl"
    if branch:
        from .fanout import recipe

        script = recipe.install(phase)
        tools.update(tcl=sha(script), parent=tools["tcl"], plan=recipe.PLAN)
    put(RECORDS / "tools.json", canonical(tools))
    for index, (label, (p, m, text)) in enumerate(jobs(phase).items()):
        with tempfile.TemporaryDirectory(dir=BUILD, prefix="circuit-") as tmp:
            folder = Path(tmp)
            error = None
            try:
                prior = None if expected is None else expected[label]
                build(folder, p, m, text, prior, script)
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                error = str(exc)
            data = contents(folder)
            if branch:
                data["tree.tcl"] = script.read_text()
            if phase == "map":
                data.update(
                    {
                        "logic/" + k: v
                        for k, v in contents(BUILD / "logic" / label).items()
                    }
                )
            meta = {"error": error, "input": lock.digest(text)}
            name = RECORDS / (label + ".json")
            put(name, io.encode(phase, label, meta, data))
            loaded, files = io.decode(phase, label, name.read_bytes())
            need(loaded == meta and files == data, "capture mismatch")
            if error:
                print(label, error, flush=True)
                continue
            stats = reports.check(phase, label, files)
            print(index, label, json.dumps(stats.get("issues", [])), flush=True)
    need(len(list(RECORDS.glob("*.json"))) == 1 + len(jobs(phase)), "lost job")


if __name__ == "__main__":
    import sys

    if sys.argv[1] == "simulate":
        simulate_frame()
    elif sys.argv[1].startswith("fanout-"):
        from .fanout import recipe

        run(recipe.phase(sys.argv[1]), branch=True)
    else:
        run(sys.argv[1])
