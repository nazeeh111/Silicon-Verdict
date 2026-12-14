"""Verify the local pre-layout trials from both issued source assignments."""

import argparse
import gzip
import json
import re
from collections import Counter
from pathlib import Path

from asic.accumulator import proof as cuts
from asic.recurrence import proof
from characterization.library import FIVE
from manufacturing.records import digest, formatted, require

from . import stage

HOME = stage.p.RECORDS
PROOFS = HOME / "qualification.json.gz"
REPORT = HOME / "qualification.json"
PIN = "685cc81075a8ac76ef4a8cae000db22eab33b726941bd029390193282f4e3552"


def read(folder):
    data = {}
    for side in stage.p.SIDES:
        order = folder / side
        files = [
            "rtl.rpt",
            "mapped.v",
            "map.ys",
            "map-proof.json",
            *(
                str(k.relative_to(order))
                for k in sorted((order / "map-proof").glob("*"))
                if k.suffix in (".log", ".ys", ".v")
            ),
        ]
        data[side] = {name: (order / name).read_text() for name in files}
    raw = formatted(data)
    require(not re.search(rb"/(?:Users|private|home|Volumes)/", raw), "local path")
    return raw


def verify(side, files, arms, kit):
    status = json.loads(files["map-proof.json"])
    claims = status["property"]
    names = (
        [f"check_{i}" for i in range(16)]
        + ["joint"]
        + ["corrupt_" + k for k in cuts.FAULTS]
    )
    require(
        set(names) == set(claims)
        and len(names) == 22
        and status["physical"] is False
        and status["arbitrary_state_bits"] == 124
        and status["evidence"] == "mapped_gate_model"
        and status["source"] == digest(kit["src/project.v"])
        and status["library"] == FIVE["files"]["lib/" + cuts.LIB.name],
        "model identity",
    )
    gate = files["mapped.v"]
    miter = proof.partition(gate, expression=lambda i, q: stage.oracle(arms, i, q))
    require(
        digest(gate.encode()) == status["net"]
        and miter == files["map-proof/partition.v"]
        and digest(miter.encode()) == status["miter"],
        "miter",
    )
    for name in names:
        target = files["map-proof/" + name + ".ys"]
        log = files["map-proof/" + name + ".log"]
        fail = name.startswith("corrupt_")
        flag = "-falsify" if fail else "-verify"
        need = "model found: FAIL!" if fail else "no model found: SUCCESS!"
        require(
            claims[name] == ("counterexample" if fail else "proved")
            and target.splitlines()[-1] == f"sat {flag} -prove {name} 0 -show-inputs"
            and [s.strip() for s in log.splitlines() if "SAT proof finished" in s]
            == ["SAT proof finished - " + need],
            "claim " + name,
        )
    line = "PASS trials=65540 checks=3145920 guards=37"
    require(
        line in files["rtl.rpt"].splitlines() and "FATAL" not in files["rtl.rpt"],
        "incomplete exercise",
    )
    return {
        "assignment": side,
        "mapping": status,
        "tests": line,
        "outcomes": dict(Counter(claims.values())),
    }


def report(folder=None):
    doc, kits = stage.designs()
    if folder:
        with PROOFS.open("xb") as f:
            f.write(gzip.compress(read(folder), mtime=0))
    raw = gzip.decompress(PROOFS.read_bytes())
    require(digest(raw) == PIN or (PIN is None and folder), "unbound trial evidence")
    data = json.loads(raw)
    summary = {
        "proofs": digest(raw),
        "assignments": digest(stage.LOCK.read_bytes()),
        "physical": False,
        "approved": False,
        "boards": False,
        "runs": [verify(k, data[k], doc["arms"], kits[k]) for k in stage.p.SIDES],
    }
    if folder:
        with REPORT.open("xb") as f:
            f.write(formatted(summary))
    require(REPORT.read_bytes() == formatted(summary), "changed qualification")
    print("CHECK", digest(raw), [v["outcomes"] for v in summary["runs"]])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", type=Path)
    args = cli.parse_args()
    report(args.record)
