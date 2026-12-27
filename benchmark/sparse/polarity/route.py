"""Rerun mapping before laying out each frozen candidate in both orientations."""

import argparse
import re
import subprocess
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark.product import asic
from benchmark.product.sources import put
from benchmark.product.timing import net_check, one

from .. import engine, lock, reports
from ..fanout import audit, recipe
from ..fir import evidence as previous
from ..program import BUILD, HERE, canonical, need, sha
from . import forecast, proof
from . import frame as F
from . import synthesis as lab

REGISTERED = "8bb7b374e8ffb570d7c4b1c0c9897329d9b5bb0c"
FORECAST = "fe1c0fca18145b274bc23ecc291fdf3bc92dbf6e53dad349c4964d4dab307ddd"
PRED = "1f80a9379906bc1f7d8c6dfd76aeed1631bc76f96786ded074313889e6c9ec0c"


def inputs():
    need(
        sha(forecast.LOCK) == FORECAST and sha(forecast.PREDICTION) == PRED,
        "freeze mismatch",
    )
    return forecast.verify()


def identity(phase, tools):
    need(phase in F.PLACE, "not a placement")
    return {
        **lab.identity(phase, tools),
        "prior_revision": REGISTERED,
        "freeze": FORECAST,
        "clock": lock.digest(recipe.script()),
        "implementation": {
            p: sha(F.HOME / p)
            for p in (
                "route.py",
                "route.sh",
                "../fanout/recipe.py",
                "../fanout/audit.py",
            )
        },
    }


def collect(folder, i, v, code, prior, script):
    lab.implement(folder, code)
    need(
        sha(folder / "net.v") == prior["map"] and lock.digest(code) == prior["source"],
        "pre-placement remap changed",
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
        proof.pair(arm, "routed.v", F.coefficients(i, v))
        for key in asic.LIBS:
            engine.sta(arm, "routed.v", key)


def placed(files, side, coeff):
    root = side + "/"
    witness = proof.verify(files, root, coeff)
    log = files[root + "route.log"]
    need("PORT_COMPLETE " + side in log.splitlines(), "missing final route")
    layout = files[root + "routed.def"]
    n, cells = reports.geometry(layout, side, 0)
    spef = files[root + "routed.spef"]
    caps = re.findall(r"^\*D_NET (\S+) ([\d.eE+\-]+)", spef, re.MULTILINE)
    need(
        len(caps) == n == len({k for k, _ in caps})
        and all(Decimal(x) > 0 for _, x in caps)
        and "*T_UNIT 1 NS" in spef
        and "*C_UNIT 1 PF" in spef
        and "*R_UNIT 1 OHM" in spef,
        "SPEF coverage and units",
    )
    row = {
        "domain": witness,
        "proof": True,
        "drc": int(one(r"^PORT_CENSUS drc (\d+)", log)),
        "antenna": int(one(r"^PORT_CENSUS antenna (\d+)", log)),
        "nets": n,
        "cells": cells,
        "views": {k: reports.timing(files, root, k, 24) for k in asic.LIBS},
        "net_sha256": lock.digest(files[root + "routed.v"]),
        "def_sha256": lock.digest(layout),
        "spef_without_date_sha256": lock.digest(
            re.sub(r"^\*DATE .*\n", "", spef, flags=re.MULTILINE)
        ),
        "cap_af": round(sum(Decimal(x) for _, x in caps) * 1000000),
    }
    row["connectivity"] = net_check.inspect(files, side, row)
    row["clock"] = audit.tree(files, side, 0)
    row["issues"] = reports.issues(row)
    return row


def inspect(files, i, v, text, prior):
    base = lab.subject(files, i, v, text)
    need(files["tree.tcl"] == recipe.script(), "wrong clock parameters")
    sides = {side: placed(files, side, F.coefficients(i, v)) for side in engine.SIDES}
    row = {
        **base,
        "sides": sides,
        "issues": [
            side + "-" + flag for side in engine.SIDES for flag in sides[side]["issues"]
        ],
    }
    previous.routed_entry(row, prior)
    return row


def run(phase):
    asic.flow.pdk(False)
    prior, _ = inputs()
    out = engine.RECORDS
    out.mkdir(exist_ok=False, parents=True)
    script = recipe.install("route0")
    put(out / "tools.json", canonical(identity(phase, engine.toolchain(phase))))
    results = {}
    total = 0
    for n, (name, (i, v, text)) in enumerate(F.group(phase).items(), 1):
        with TemporaryDirectory(dir=BUILD, prefix="polarity-") as tmp:
            folder = Path(tmp)
            error = None
            try:
                collect(folder, i, v, text, prior[name], script)
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                error = str(exc)
            files, size = lab.capture(
                phase, name, folder, text, error, {"tree.tcl": script.read_text()}
            )
            total += size
            if error:
                print("Failed", name, error, flush=True)
                continue
            results[name] = inspect(files, i, v, text, prior[name])
            print(phase, n, name, results[name]["issues"], total, "bytes", flush=True)
    need(results.keys() == F.group(phase).keys(), "incomplete layout batch")
    put(out / "summary.json", canonical(results))
    need(len(list(out.glob("*.json"))) == len(results) + 2, "report inventory")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=F.PLACE)
    run(cli.parse_args().phase)
