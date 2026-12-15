"""Prove local next-state equalities over an explicit partition of prior states."""

import gzip
import json
import os
import re
from argparse import ArgumentParser
from pathlib import Path

from benchmark.product import io
from characterization.library import FIVE

from . import design as d
from . import formal
from .design import digest, formatted, require, write

CLAIMS = (*formal.POSITIVE, *formal.NEGATIVE)
MOSAIC = tuple(range(16))
DONE = "SAT proof finished - no model found: SUCCESS!"
BAD = "SAT proof finished - model found: FAIL!"


def queries(claim):
    require(claim in CLAIMS, "unexpected obligation")
    if not claim.startswith("word"):
        return [
            "sat "
            + ("-verify" if claim in formal.POSITIVE else "-falsify")
            + f" -prove {claim} 0 -show-inputs"
        ]
    start = int(claim[-1]) * 16
    # The same four STATE bits only. No constraint on control, reset, clock or data inputs.
    return [
        f"sat -set prior[{start + 7}:{start + 4}] 4'd{i} -verify -prove {claim} 0 -show-inputs"
        for i in MOSAIC
    ]


def code(claim):
    # Freeze relative paths independently of the output location.
    return (
        f"""read_liberty -ignore_miss_func cells.lib
read_verilog -sv miter.v
prep -flatten -top {d.TOP}
check -assert
delete -output o:* w:{claim} %d
opt_clean -purge
"""
        + "\n".join(queries(claim))
        + "\n"
    )


def validate(claim, log):
    positive = claim in formal.POSITIVE
    item = DONE if positive else BAD
    count = len(queries(claim))
    require(
        log.count("SAT proof finished") == log.count(item) == count
        and log.count("Solving problem with") == count
        and log.count("Import proof-constraint:") == count
        and log.splitlines().count(f"Import proof-constraint: \\{claim} = 1'0") == count
        and "ERROR:" not in log,
        "unconfirmed SAT count",
    )
    if claim.startswith("word"):
        bit = int(claim[-1]) * 16
        bindings = re.findall(
            r"(?m)^Import set-constraint: \\prior\s*\[(\d+):(\d+)\] = 4'([01]{4})\s*$",
            log,
        )
        require(
            log.count("Import set-constraint:") == len(bindings)
            and [(int(x), int(y), int(v, 2)) for x, y, v in bindings]
            == [(bit + 7, bit + 4, v) for v in MOSAIC],
            "wrong or incomplete partition",
        )
    else:
        require("Import set-constraint:" not in log, "unexpected assumption")
    return {"decision": "proved" if positive else "counterexample", "solves": count}


def inspect(mode, net, raw):
    require(
        set(raw)
        == {"mode", "network", "miter", "library", "logs", "physical", "approved"}
        and raw["physical"] is raw["approved"] is False
        and raw["mode"] == mode
        and raw["network"] == digest(net)
        and raw["miter"] == digest(formal.miter(mode, net.decode()).encode())
        and raw["library"] == FIVE["files"]["lib/" + formal.LIB.name]
        and set(raw["logs"]) == set(CLAIMS),
        "unrecognized claim set",
    )
    proof = {}
    for name, record in raw["logs"].items():
        require(code(name) == record["query"], "changed command")
        proof[name] = validate(name, record["transcript"])
    require(sum(v["solves"] for v in proof.values()) == 81, "proof size")
    return proof


def run(mode, net, path):
    doc = formal.miter(mode, net.decode()).encode()
    library = formal.LIB.read_bytes()
    require(
        digest(library) == FIVE["files"]["lib/" + formal.LIB.name],
        "different Liberty file",
    )
    path.mkdir(exist_ok=False, parents=True)
    write(path / "miter.v", doc)
    os.symlink(os.path.relpath(formal.LIB, path), path / "cells.lib")
    raw = {
        "mode": mode,
        "network": digest(net),
        "miter": digest(doc),
        "library": digest(library),
        "logs": {},
        "physical": False,
        "approved": False,
    }
    for name in CLAIMS:
        src = code(name)
        write(path / (name + ".ys"), src.encode())
        log = io.run(path, ["yosys", "-s", name + ".ys"], name + ".log", timeout=5400)
        record = {"query": src, "transcript": log}
        print(mode, name, validate(name, log), flush=True)
        raw["logs"][name] = record
    inspect(mode, net, raw)
    encoded = formatted(raw)
    write(path / "proof.json.gz", gzip.compress(encoded, mtime=0))
    print(mode, digest(encoded), flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=d.MODES)
    cli.add_argument("net", type=Path)
    cli.add_argument("place", type=Path)
    cli.add_argument("--replay", action="store_true")
    a = cli.parse_args()
    if a.replay:
        print(
            inspect(
                a.mode,
                a.net.read_bytes(),
                json.loads(gzip.decompress(a.place.read_bytes())),
            )
        )
    else:
        run(a.mode, a.net.read_bytes(), a.place)
