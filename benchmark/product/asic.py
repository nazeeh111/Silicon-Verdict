"""Build and prove the IHP product fixture. Only the placed phase runs OpenROAD."""

import os

from benchmark.portability import flow

from . import fixture as fx
from .io import run
from .sources import HERE, need, put, sha

SIDES = ("left", "right")
LIBS = flow.LIBS
BASE = HERE.parent / "portability"


def tool(folder, argv, log, **extras):
    cfg = {"SCRIPT": BASE, "PDK": flow.PDK, "RCX": flow.RULES, **extras}
    return run(
        folder, argv, log, timeout=1800, **{"SV4_" + k: str(v) for k, v in cfg.items()}
    )


def verify(folder, net):
    put(folder / "oracle.v", fx.ORACLE.encode())
    put(
        folder / "proof.ys", fx.proof(net, os.path.relpath(LIBS["tt"], folder)).encode()
    )
    tool(folder, ["yosys", "-s", "proof.ys"], "proof.log")


def report(folder, net, view):
    stage = "ideal" if net == "net.v" else "extracted"
    tool(
        folder,
        ["sta", "-no_init", "-exit", str(BASE / "read.tcl")],
        "timing-" + view + ".log",
        NET=net,
        LIB=LIBS[view],
        STAGE=stage,
    )
    names = ["max", "min", "setup", "limits"]
    if stage == "extracted":
        names.append("annotation")
    for k in names:
        source = folder / (k + ".rpt")
        target = folder / (view + "-" + k + ".rpt")
        need(source.is_file() and not target.exists(), "timing output")
        source.rename(target)


def generate(label, source, folder, expected=None):
    put(folder / "dut.v", source.encode())
    put(folder / "wrapper.v", fx.wrapper().encode())
    script = fx.mapping(label, os.path.relpath(LIBS["tt"], folder))
    put(folder / "map.ys", script.encode())
    tool(folder, ["yosys", "-s", "map.ys"], "map.log")
    if expected is not None:
        need(
            sha((folder / "net.v").read_bytes()) == expected,
            "different map before placement",
        )
    verify(folder, "net.v")
    report(folder, "net.v", "tt")
    if expected is None:
        return
    for side in SIDES:
        arm = folder / side
        arm.mkdir(exist_ok=False)
        tool(
            arm,
            ["openroad", "-no_init", "-threads", "1", "-exit", str(HERE / "route.tcl")],
            "route.log",
            MIRROR=side,
        )
        verify(arm, "routed.v")
        for c in LIBS:
            report(arm, "routed.v", c)
