"""Check source words and retain timing data for the isolated FPGA fixture."""

from . import fixture as fx
from . import truth
from .io import run
from .sources import need, put, sha


def generate(label, source, out):
    for file, value in (
        ("dut.v", source),
        ("test.sv", fx.RTL_TEST),
        ("pins.pcf", fx.PCF),
        ("ice.v", fx.ICE),
        ("logic.ys", fx.logic(label)),
    ):
        put(out / file, value.encode())
    run(
        out,
        ["iverilog", "-g2012", "-s", "verify", "-o", "test.vvp", "dut.v", "test.sv"],
        "iverilog.log",
    )
    run(out, ["vvp", "test.vvp"], "products.log")
    run(out, ["yosys", "-s", "logic.ys"], "logic.log")
    for seed in fx.SEEDS:
        run(out, fx.pnr(seed), f"route-{seed}.log")


def transformed(log, label, n):
    rows = [row.strip() for row in log.splitlines()]
    need(
        rows.count("SV_PRODUCT_BOOTH_APPLIED") == (n if label == "booth" else 0),
        "Booth transformation proof",
    )


def inspect(label, source, files):
    fixed = {
        "test.sv": fx.RTL_TEST,
        "ice.v": fx.ICE,
        "pins.pcf": fx.PCF,
        "logic.ys": fx.logic(label),
    }
    names = (
        set(fixed)
        | {"iverilog.log", "products.log", "logic.log", "ice.json", "simple.json"}
        | {f"route-{seed}.{s}" for seed in fx.SEEDS for s in ("json", "log")}
    )
    need(
        files.keys() == names and all(files[n] == v for n, v in fixed.items()),
        "logic record closure",
    )
    need(
        files["products.log"].splitlines().count("PASS 65536 products in both orders")
        == 1
        and "FATAL:" not in files["products.log"]
        and "SV_LOGIC_DONE" in files["logic.log"].splitlines(),
        "RTL or map failure",
    )
    transformed(files["logic.log"], label, 2)
    for seed in fx.SEEDS:
        need(
            "Program finished normally." in files[f"route-{seed}.log"], "nextpnr status"
        )
    summary = truth.logic(files)
    return {
        **summary,
        "source": sha(source.encode()),
        "stimuli": 65536,
        "swapped": 65536,
    }
