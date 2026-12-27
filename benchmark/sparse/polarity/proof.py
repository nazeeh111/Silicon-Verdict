"""Produce and replay complete-domain certificates for the last-sample change."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark.product import io
from benchmark.product.sources import put

from .. import engine, lock, reports, rtl
from ..fir import domain, place, proof
from ..program import HERE, canonical, need, sha
from . import frame


def library(depth):
    return (
        "../" * depth + engine.asic.LIBS["tt"].relative_to(HERE.parents[1]).as_posix()
    )


def pair(folder, net, coeff):
    sequential = net != "dut.v"
    code = proof.script(net, engine.library(folder) if sequential else None, coeff)
    put(folder / "proof.ys", code.encode())
    io.run(folder, ["yosys", "-s", "proof.ys"], "proof.log", timeout=180)
    file = folder / "untrimmed.raw"
    top = json.loads(file.read_bytes())["modules"]["wrapper" if sequential else "dut"]
    if net == "routed.v":
        network, note = place.project((folder / net).read_text(), top)
        put(folder / place.NAME, canonical(note))
    else:
        network = domain.export(top, sequential)
    record = {
        "network": network,
        "subject": sha(folder / net),
        "recipe": sha(folder / "proof.ys"),
    }
    put(folder / "circuit.json", canonical(record))


def verify(files, prefix, coeff):
    seq = prefix != "logic/"
    routed = seq and bool(prefix)
    if routed:
        place.verify_side(files, prefix.rstrip("/"))
    net = "routed.v" if routed else "net.v" if seq else "dut.v"
    text = proof.script(net, library(4 if routed else 3) if seq else None, coeff)
    obj = json.loads(files[prefix + "circuit.json"])
    need(
        files[prefix + "proof.ys"] == text
        and obj["recipe"] == lock.digest(text)
        and obj["subject"] == lock.digest(files[prefix + net])
        and canonical(obj) == files[prefix + "circuit.json"].encode()
        and [
            s.strip()
            for s in files[prefix + "proof.log"].splitlines()
            if "SAT proof finished" in s
        ]
        == reports.sv.PROOF,
        "subject, signed script or deliberate SAT failure",
    )
    return domain.check(obj["network"], seq, coeff)


def simulate(folder, i, v, code):
    put(folder / "dut.v", code.encode())
    put(folder / "trial.sv", rtl.testbench(0, v).encode())
    put(folder / "vectors.hex", frame.mixed(i, v).encode())
    put(folder / "inputs.txt", (sha(folder / "vectors.hex") + "\n").encode())
    io.run(
        folder,
        ["iverilog", "-g2012", "-s", "trial", "-o", "sim.vvp", "dut.v", "trial.sv"],
        "compile.log",
    )
    log = io.run(folder, ["vvp", "sim.vvp"], "simulate.log")
    need(log.splitlines().count("PASS 4096 mixed words") == 1, "RTL simulation")
    pair(folder, "dut.v", frame.coefficients(i, v))


def inspect_logic(files, i, v, code):
    need(
        files["logic/dut.v"] == code
        and files["logic/trial.sv"] == rtl.testbench(0, v)
        and files["logic/inputs.txt"] == lock.digest(frame.mixed(i, v)) + "\n"
        and files["logic/simulate.log"].splitlines().count("PASS 4096 mixed words")
        == 1,
        "mixed vector coverage",
    )
    return verify(files, "logic/", frame.coefficients(i, v))


def probe(job):
    i, v, code = frame.frozen()[1][job]
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        simulate(folder, i, v, code)
        files = {"logic/" + k: d for k, d in engine.contents(folder).items()}
        ok = inspect_logic(files, i, v, code)
        print(job, ok, flush=True)
        rec = json.loads(files["logic/circuit.json"])
        rec["network"]["ports"]["y"].reverse()
        files["logic/circuit.json"] = canonical(rec).decode()
        try:
            inspect_logic(files, i, v, code)
        except ValueError as exc:
            need("wrong bit" in str(exc), "unexpected corruption response")
            print("Reversed output rejected", exc, flush=True)
        else:
            raise ValueError("permuted output passed")


if __name__ == "__main__":
    for label in ("p0v3-direct", "p7v5-sparse", "p2v5-weave"):
        probe(label)
