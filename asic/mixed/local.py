"""Replay the original mapped experiments without installing a PDK or a SAT solver."""

import argparse
import gzip
import json
import re
from pathlib import Path

from characterization.library import FIVE

from . import design, exercise, graph, partitions, probes
from .design import digest, formatted, require

ROOT = design.HERE / "records" / "mapped"
PINS = {
    "mixed": "6a11fd15a52a766de592483e018e36e6b20823b7223d1f8cbfe8e189ec975f6a",
    "swapped": "9f739d806d888ebc82e7ae57feb3f2a7c9ad48e7e479367389ff77d25730936b",
}


def encode(mapped, logic, proof):
    circuit = (mapped / "mapped.v").read_bytes()
    require(
        all(
            (logic / folder / "chip.v").read_bytes() == circuit
            for folder in ("mapped-1", "pins-1")
        ),
        "different simulation circuit",
    )

    def load(p):
        return json.loads(p.read_bytes())

    packet = formatted(
        {
            "schema": "sv-mapped-1",
            "physical": False,
            "approved": False,
            "registration": design.PIN,
            "mapping": load(mapped / "map.json"),
            "netlist": circuit.decode(),
            "sat": json.loads(gzip.decompress(proof.read_bytes())),
            "source": load(logic / "source/results.json"),
            "mapped": load(logic / "mapped-1/results.json"),
            "pins": load(logic / "pins-1/evidence.json"),
            "chains": load(logic / "pins-1/chains.json"),
        }
    )
    require(not re.search(rb"/(?:Users|private|home|tmp)/", packet), "nonportable path")
    return packet


def inspect(mode, packet, recompute=True):
    p = json.loads(packet)
    net = p["netlist"].encode()
    rtl = design.rtl(mode)
    mapping = p["mapping"]
    require(
        p["registration"] == design.PIN
        and p["physical"] is p["approved"] is False
        and p["schema"] == "sv-mapped-1"
        and mapping["physical"] is mapping["approved"] is False
        and mapping["mode"] == mode
        and mapping["netlist"] == digest(net)
        and mapping["source"] == digest(rtl),
        "unknown mapping",
    )
    verdict = partitions.inspect(mode, net, p["sat"])
    models = {n: FIVE["files"]["verilog/" + n] for n in exercise.CELLS}
    for stage, body in (("source", rtl), ("mapped", net)):
        r = p[stage]
        require(
            r["view"] == stage
            and r["mode"] == mode
            and r["input"] == digest(body)
            and r["bench"] == digest(design.bench(mode))
            and r["models"] == models
            and r["evidence"] == "functional_cell_simulation"
            and r["n"] == 256
            and r["physical"] is r["approved"] is False
            and exercise.check(mode, r["logs"], r["n"]) == r["checked"],
            "bad test receipt",
        )
    chains = p["chains"]
    require(
        p["mapped"]["checked"] == p["source"]["checked"]
        and p["pins"] == probes.validate(mode, net, chains, p["pins"]["logs"]),
        "different gate simulation",
    )
    if recompute:
        require(graph.verify(net) == chains, "different settled arithmetic")
    return {
        "mode": mode,
        "proofs": sum(
            v["solves"] for v in verdict.values() if v["decision"] == "proved"
        ),
        "faults": sum(
            v["solves"] for v in verdict.values() if v["decision"] == "counterexample"
        ),
        "stable": sum(map(len, chains["stable"].values())),
        "pins": p["pins"]["pins"],
        "bus": p["source"]["checked"]["reference"],
        "packet": digest(packet),
        "physical": False,
        "approved": False,
    }


def read(mode, recompute=True):
    packet = gzip.decompress((ROOT / (mode + ".json.gz")).read_bytes())
    require(PINS.get(mode) == digest(packet), "unrecognized local receipts")
    return inspect(mode, packet, recompute)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=design.MODES)
    p.add_argument(
        "--import-files", nargs=3, metavar=("MAPPED", "LOGIC", "PROOF"), type=Path
    )
    p.add_argument(
        "--quick",
        action="store_true",
        help="Check the sealed packet and transcripts, skipping truth table regeneration",
    )
    a = p.parse_args()
    design.check()
    if a.import_files:
        require(a.mode not in PINS and not a.quick, "sealed import")
        packet = encode(*a.import_files)
        print(inspect(a.mode, packet))
        design.write(ROOT / (a.mode + ".json.gz"), gzip.compress(packet, mtime=0))
        print("MAPPED", a.mode, digest(packet))
    else:
        print(read(a.mode, not a.quick))
