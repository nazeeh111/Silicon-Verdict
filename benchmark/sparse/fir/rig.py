"""Apply the established Yosys / OpenROAD fixture with the FIR proof reader."""

import argparse
import json
import re
import subprocess
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark.product import asic, io
from benchmark.product.sources import put
from benchmark.product.timing import net_check, one

from .. import engine, lock, reports, rtl, vectors
from ..fanout import audit, recipe
from ..program import BUILD, HERE, canonical, need, sha
from . import frame as F
from . import proof

FRAME_SHA = "894c0574158068073604b5b6f3e8face35f9babc86c92343626a30fd0325b527"
CODE = (
    "frame.py",
    "rig.py",
    "proof.py",
    "domain.py",
    "run.sh",
    "../reports.py",
    "../vectors.py",
    "../rtl.py",
    "../fanout/recipe.py",
    "../fanout/audit.py",
)
PREFIX = "audit/sparse/records/"


def collect(folder, i, v, text, prior, script):
    put(folder / "dut.v", text.encode())
    put(folder / "wrapper.v", rtl.wrapper(0).encode())
    put(folder / "map.ys", engine.mapping(engine.library(folder)).encode())
    asic.tool(folder, ["yosys", "-s", "map.ys"], "map.log")
    if prior is None:
        proof.compile_graph(folder, "net.v", i, v)
        engine.sta(folder, "net.v", "tt")
        return
    need(
        sha(folder / "net.v") == prior["map"] and prior["source"] == lock.digest(text),
        "changed mapped design",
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
        proof.compile_graph(arm, "routed.v", i, v)
        for corner in asic.LIBS:
            engine.sta(arm, "routed.v", corner)


def mapped(files, i, v):
    checks = {
        k: proof.check(files, prefix, i, v)
        for k, prefix in (("rtl", "logic/"), ("mapped", ""))
    }
    need(checks["rtl"]["truth"] == checks["mapped"]["truth"], "different function")
    need(
        files["logic/dut.v"] == files["dut.v"]
        and files["logic/trial.sv"] == rtl.testbench(0, v)
        and files["logic/simulate.log"].splitlines().count("PASS 4096 mixed words") == 1
        and files["logic/inputs.txt"] == lock.digest(F.mixed(i, v)) + "\n",
        "mixed stimuli",
    )
    log = files["map.log"]
    area = one(r"^ *Chip area for module '\\wrapper': +(\d+\.\d+) *$", log)
    times = reports.timing(files, "", "tt", 24)
    need(not times["missing_checks"] and Decimal(area) > 0, "ideal coverage")
    top = json.loads(files["simple.json"])["modules"]["dut"]
    logic = vectors.transport(top, 0, (i, v), reference=F.golden)
    need(logic["frame"] == F.inputs()[0]["transition_sha256"], "transition frame")
    return {
        "logic": logic,
        "area_um2": area,
        "ideal": times,
        "proof": True,
        "domain": checks,
    }


def placed(files, side, i, v):
    # Same physical admission rules as sparse.reports.placed. The checks
    # below use different arithmetic proof files for the weighted kernels.
    prefix = side + "/"
    certificate = proof.check(files, prefix, i, v)
    log = files[prefix + "route.log"]
    need("PORT_COMPLETE " + side in log.splitlines(), "route completion")
    design = files[prefix + "routed.def"]
    n, cells = reports.geometry(design, side, 0)
    spef = files[prefix + "routed.spef"]
    caps = re.findall(r"^\*D_NET (\S+) ([\d.eE+\-]+)", spef, re.MULTILINE)
    need(
        n == len(caps) == len({k for k, _ in caps})
        and all(Decimal(v) > 0 for _, v in caps)
        and "*T_UNIT 1 NS" in spef
        and "*C_UNIT 1 PF" in spef
        and "*R_UNIT 1 OHM" in spef,
        "SPEF",
    )
    report = {
        "drc": int(one(r"^PORT_CENSUS drc (\d+)", log)),
        "antenna": int(one(r"^PORT_CENSUS antenna (\d+)", log)),
        "nets": n,
        "cells": cells,
        "views": {c: reports.timing(files, prefix, c, 24) for c in engine.asic.LIBS},
        "proof": True,
        "net_sha256": sha(files[prefix + "routed.v"].encode()),
        "def_sha256": sha(design.encode()),
        "spef_without_date_sha256": sha(
            re.sub(r"^\*DATE .*\n", "", spef, flags=re.MULTILINE).encode()
        ),
        "cap_af": round(sum(Decimal(v) for _, v in caps) * 1000000),
    }
    report["connectivity"] = net_check.inspect(files, side, report)
    report["domain"] = certificate
    report["clock"] = audit.tree(files, side, 0)
    report["issues"] = reports.issues(report)
    return report


def inspect(phase, job, files):
    i, v, text = F.jobs(phase)[job]
    lib = "../../../" + asic.LIBS["tt"].relative_to(HERE.parents[1]).as_posix()
    need(
        files["dut.v"] == text
        and files["wrapper.v"] == rtl.wrapper(0)
        and files["map.ys"] == engine.mapping(lib)
        and "SV_SPARSE_MAPPED" in files["map.log"].splitlines()
        and files["net.v"].count("sg13cmos5l_dfrbpq_1 ") == 34,
        "map changed",
    )
    base = {
        "family": i,
        "variant": v,
        "source": lock.digest(text),
        "map": lock.digest(files["net.v"]),
    }
    if phase in F.MAPS:
        return {**base, **mapped(files, i, v)}
    need(files["tree.tcl"] == recipe.script(), "clock recipe")
    sides = {s: placed(files, s, i, v) for s in engine.SIDES}
    return {
        **base,
        "sides": sides,
        "issues": [side + "-" + k for side in sides for k in sides[side]["issues"]],
    }


def identity(phase, tools):
    return {
        **tools,
        "phase": phase,
        "study": F.PLAN,
        "filters": sha(F.FRAME),
        "clock": lock.digest(recipe.script()),
        "code": {s: sha(F.HERE / s) for s in CODE},
        "predictions": sha(F.PREDICTION) if phase in F.ROUTES else None,
    }


def stage(phase):
    need(phase in F.MAPS + F.ROUTES, "phase")
    return ("fir-" if phase in F.MAPS else "process-fir-") + phase


def run(phase):
    asic.flow.pdk(False)
    script = forecast = None
    if phase in F.ROUTES:
        from . import forecast as saved

        forecast = saved.check()
        script = recipe.install("route0")
    out = engine.RECORDS
    out.mkdir(exist_ok=False, parents=True)
    put(out / "tools.json", canonical(identity(phase, engine.toolchain(phase))))
    tally = 0
    for index, (label, (i, v, text)) in enumerate(F.jobs(phase).items()):
        with TemporaryDirectory(dir=BUILD, prefix="filter-") as tmp:
            folder = Path(tmp)
            error = None
            try:
                collect(
                    folder,
                    i,
                    v,
                    text,
                    None if forecast is None else forecast["screen"][label],
                    script,
                )
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                error = str(exc)
            files = engine.contents(folder)
            if forecast is None:
                logic = engine.contents(BUILD / "logic" / label)
                files.update({"logic/" + name: val for name, val in logic.items()})
            else:
                files["tree.tcl"] = script.read_text()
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
            row = inspect(phase, label, files)
            if forecast is not None:
                want = forecast["screen"][label]["domain"]["mapped"]["truth"]
                need(
                    all(s["domain"]["truth"] == want for s in row["sides"].values()),
                    "different routed function",
                )
            print(index, label, row.get("issues", []), tally, "bytes", flush=True)
    need(len(list(out.glob("*.json"))) == len(F.jobs(phase)) + 1, "incomplete batch")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=F.MAPS + F.ROUTES)
    p.add_argument("--simulate", action="store_true")
    args = p.parse_args()
    need(sha(F.FRAME) == FRAME_SHA, "population drift")
    if args.simulate:
        need(args.phase in F.MAPS, "unexpected RTL run")
        for index, (label, (i, v, text)) in enumerate(F.jobs(args.phase).items()):
            folder = BUILD / "logic" / label
            folder.mkdir(parents=True)
            proof.simulate(folder, i, v, text)
            if index % 10 == 0:
                print(index, label, "simulated", flush=True)
    else:
        run(args.phase)


if __name__ == "__main__":
    main()
