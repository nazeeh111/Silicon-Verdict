"""Proof production and checking for RTL, mapped and routed designs.

Keep the full, compact AND/inverter graph as a witness. SAT screens one
fixed word plus a deliberate top-bit error. The exhaustive arithmetic
proof is separate and does not assume anything about unchecked inputs.
"""

import json
from pathlib import Path

from benchmark.product import io
from benchmark.product.sources import put

from .. import engine, lock, reports, rtl
from ..program import HERE, canonical, need, sha
from . import domain as D
from . import frame as F


def script(net, lib, coeff):
    reg = net != "dut.v"
    need(net in ("dut.v", "net.v", "routed.v") and bool(lib) == reg, "proof subject")
    top = "wrapper" if reg else "dut"
    start = f"read_liberty -ignore_miss_func {lib}\n" if reg else ""
    flags = " -set rstn 1 -seq 3 -prove-skip 2" if reg else ""
    expected = D.scalar(coeff, 0)
    return (
        start
        + f"""read_verilog {net}
prep -top {top} -flatten
async2sync
dffunmap
techmap
opt_clean
aigmap
opt_clean
check -assert
write_json untrimmed.raw
sat -verify{flags} -set x 0 -prove y {expected} -show x
sat{flags} -set x 0 -prove y {expected ^ 512} -show x
"""
    )


def compile_graph(folder, net, i, v):
    reg = net != "dut.v"
    code = script(net, engine.library(folder) if reg else None, F.coefficients(i, v))
    put(folder / "proof.ys", code.encode())
    io.run(folder, ["yosys", "-s", "proof.ys"], "proof.log", timeout=150)
    obj = folder / "untrimmed.raw"
    top = json.loads(obj.read_bytes())["modules"]["wrapper" if reg else "dut"]
    view = D.export(top, reg)
    # Only an invocation-scoped file generated above. The compact graph retains
    # all of the ports, drivers, gate types, edges and output dependencies.
    obj.unlink()
    record = {
        "network": view,
        "subject": sha(folder / net),
        "recipe": sha(folder / "proof.ys"),
    }
    put(folder / "circuit.json", canonical(record))


def check(files, prefix, i, v):
    reg = prefix != "logic/"
    lib = None
    if reg:
        up = "../" * (3 + int(bool(prefix)))
        lib = up + engine.asic.LIBS["tt"].relative_to(HERE.parents[1]).as_posix()
    net = "dut.v" if not reg else "routed.v" if prefix else "net.v"
    coeff = F.coefficients(i, v)
    code = script(net, lib, coeff)
    proof = files[prefix + "proof.log"]
    data = files[prefix + "circuit.json"]
    record = json.loads(data)
    need(
        files[prefix + "proof.ys"] == code
        and record["subject"] == lock.digest(files[prefix + net])
        and record["recipe"] == lock.digest(code)
        and canonical(record) == data.encode()
        and [s.strip() for s in proof.splitlines() if "SAT proof finished" in s]
        == reports.sv.PROOF,
        "incorrect subject, zero check or top-bit control",
    )
    return D.check(record["network"], reg, coeff)


def simulate(folder, i, v, text):
    put(folder / "dut.v", text.encode())
    put(folder / "trial.sv", rtl.testbench(0, v).encode())
    put(folder / "vectors.hex", F.mixed(i, v).encode())
    put(folder / "inputs.txt", (sha(folder / "vectors.hex") + "\n").encode())
    io.run(
        folder,
        ["iverilog", "-g2012", "-s", "trial", "-o", "sim.vvp", "dut.v", "trial.sv"],
        "compile.log",
    )
    log = io.run(folder, ["vvp", "sim.vvp"], "simulate.log")
    need(
        log.splitlines().count("PASS 4096 mixed words") == 1,
        "incomplete RTL simulation",
    )
    compile_graph(folder, "dut.v", i, v)


def examples():
    from tempfile import TemporaryDirectory

    for j in (
        "f7v6-folded",
        "f0v0-coupled",
        "f3v7-weave",
        "f7v5-sparse",
        "f6v2-digits",
    ):
        i, v, text = F.jobs("all")[j]
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            simulate(folder, i, v, text)
            files = {"logic/" + k: v for k, v in engine.contents(folder).items()}
            result = check(files, "logic/", i, v)
            print(j, result, flush=True)
            if j == "f7v6-folded":
                rec = json.loads(files["logic/circuit.json"])
                rec["network"]["ports"]["y"].reverse()
                files["logic/circuit.json"] = canonical(rec).decode()
                try:
                    check(files, "logic/", i, v)
                except ValueError as exc:
                    need("wrong bit" in str(exc), "unexpected fault response")
                    print("Bit reversal rejected:", exc, flush=True)
                else:
                    raise ValueError("altered wiring passed")


if __name__ == "__main__":
    examples()
