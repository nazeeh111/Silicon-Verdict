"""Repeat mapped SAT without case splitting and sweep every starting word over the bus."""

import argparse
import gzip
import json
import os

from benchmark.product import io
from characterization import library

from . import design as d
from . import exercise, formal, local
from . import partitions as p
from .design import digest, formatted, require, write

OUT = d.BUILD / "reports"


def solve(claim):
    require(claim in p.CLAIMS, "claim")
    header = p.code(claim).split("\nsat ", 1)[0]
    mode = "-verify" if claim in formal.POSITIVE else "-falsify"
    return f"{header}\nsat {mode} -prove {claim} 0 -show-inputs\n"


def validate(key, receipt):
    log = receipt["transcript"]
    target = p.DONE if key in formal.POSITIVE else p.BAD
    require(
        receipt["query"] == solve(key)
        and log.count("Solving problem with") == 1
        and log.count("SAT proof finished") == log.count(target) == 1
        and "Import set-constraint:" not in log
        and "ERROR:" not in log
        and log.count("Import proof-constraint:") == 1
        and log.splitlines().count(f"Import proof-constraint: \\{key} = 1'0") == 1,
        "unverified SAT result " + key,
    )


def inputs(mode):
    data = gzip.decompress((local.ROOT / (mode + ".json.gz")).read_bytes())
    require(local.PINS[mode] == digest(data), "wrong mapping")
    net = json.loads(data)["netlist"]
    return net, formal.miter(mode, net).encode()


def verify(mode, trial):
    net, miter = inputs(mode)
    require(
        trial["mode"] == mode
        and trial["registration"] == d.PIN
        and trial["mapping"] == local.PINS[mode]
        and trial["network"] == digest(net.encode())
        and trial["miter"] == digest(miter)
        and trial["library"] == library.FIVE["files"]["lib/" + formal.LIB.name]
        and trial["physical"] is trial["approved"] is False
        and set(trial["logs"]) == set(p.CLAIMS),
        "wrong solver inputs",
    )
    for k, body in trial["logs"].items():
        validate(k, body)
    sweep = trial["sweep"]
    require(
        sweep["n"] == 65536
        and sweep["view"] == "source"
        and sweep["mode"] == mode
        and sweep["physical"] is sweep["approved"] is False
        and sweep["bench"] == digest(d.bench(mode))
        and sweep["input"] == digest(d.rtl(mode))
        and sweep["models"]
        == {n: library.FIVE["files"]["verilog/" + n] for n in exercise.CELLS}
        and sweep["checked"] == exercise.check(mode, sweep["logs"], 65536),
        "bad bus sweep",
    )
    return sweep["checked"]["reference"]


def run(mode, fetch=False):
    d.check()
    library.verify(fetch)
    net, miter = inputs(mode)
    work = d.BUILD / ("whole-" + mode)
    work.mkdir(exist_ok=False, parents=True)
    write(work / "miter.v", miter)
    os.symlink(os.path.relpath(formal.LIB, work), work / "cells.lib")
    trial = {
        "physical": False,
        "approved": False,
        "registration": d.PIN,
        "mode": mode,
        "mapping": local.PINS[mode],
        "network": digest(net.encode()),
        "miter": digest(miter),
        "library": digest(formal.LIB.read_bytes()),
        "logs": {},
    }
    for k in p.CLAIMS:
        src = solve(k)
        write(work / (k + ".ys"), src.encode())
        raw = io.run(work, ["yosys", "-s", k + ".ys"], k + ".log", timeout=6000)
        item = {"query": src, "transcript": raw}
        validate(k, item)
        trial["logs"][k] = item
        print(k, "confirmed", flush=True)
    trial["sweep"] = exercise.exercise(
        mode, "source", d.rtl(mode), work / "sweep", 65536
    )
    print(verify(mode, trial))
    write(OUT / "whole.json", formatted(trial))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=d.MODES)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    run(args.mode, args.fetch)
