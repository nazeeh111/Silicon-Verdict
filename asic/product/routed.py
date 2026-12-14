"""Verify an independent local replay of the routed circuit without running a timing solver."""

import argparse
import gzip
import json
import re
import tempfile
from pathlib import Path

from benchmark.product.sources import dump, need, put, sha

from . import coverage, delivery, device, proof, trials, verify

ARTIFACT = coverage.OUTPUT / "mask-local.json.gz"
PIN = "9ae0a9bde20137d35143ab0a2b26d4462d7f85b12fe44225d200dc5b03479086"


def harvest(formal, logic):
    data = {
        "proof": json.loads((formal / "claims.json").read_bytes()),
        "proofs": {
            f.name: f.read_text()
            for f in formal.iterdir()
            if f.suffix in (".ys", ".log", ".v")
        },
        "exercise": json.loads((logic / "score.json").read_bytes()),
        "logs": {f.stem: f.read_text() for f in logic.glob("*.rpt")},
        "net": (logic / "chip.v").read_text(),
        "test": (logic / "tb.sv").read_text(),
        "physical": False,
        "approved": False,
    }
    need(
        not re.search(rb"/(Users|private|Volumes|home)/", dump(data)),
        "nonportable evidence",
    )
    return data


def validate(data):
    source = data["net"].encode()
    report = json.loads((delivery.PINS / "mask-report.json").read_bytes())
    need(
        data["physical"] is data["approved"] is report["physical"] is False
        and sha(source) == report["netlist"]
        and data["test"].encode() == (device.BASE / "tb.sv").read_bytes(),
        "altered trial inputs",
    )
    trials.formal(data["proof"], source, data["proofs"])
    trials.simulate(data["exercise"], source, data["logs"])
    return source


def read():
    body = gzip.decompress(ARTIFACT.read_bytes())
    need(sha(body) == PIN, "local check digest")
    item = json.loads(body)
    validate(item)
    return item


def repeat(fetch=False):
    from benchmark.product import asic

    if fetch:
        asic.flow.pdk(True)
    prior = read()
    net = delivery.record("mask", fetch)[1]
    need(prior["net"].encode() == net, "layout source")
    device.BUILD.mkdir(exist_ok=True, parents=True)
    base = Path(tempfile.mkdtemp(dir=device.BUILD, prefix="local-mask-"))
    logic = base / "logic"
    cert = base / "formal"
    put(cert / "claims.json", dump(proof.verify(net.decode(), cert)))
    verify.exercise(logic, net, 256)
    copy = harvest(cert, logic)
    need(
        validate(copy) == net
        and all(prior[k] == copy[k] for k in ("proof", "exercise", "test")),
        "different functional outcome",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", nargs=2, type=Path, metavar=("CERTIFICATES", "GATE"))
    p.add_argument("--live", action="store_true")
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    if a.record:
        need(not ARTIFACT.exists() and PIN is None, "sealed local replay")
        entry = harvest(*a.record)
        validate(entry)
        put(ARTIFACT, gzip.compress(dump(entry), mtime=0))
        print("LOCAL", sha(dump(entry)))
    else:
        if a.live or a.fetch:
            repeat(a.fetch)
        data = read()
        print(
            data["proof"]["gates"],
            data["proof"]["claims"],
            data["exercise"]["tests"]["reference"],
        )
