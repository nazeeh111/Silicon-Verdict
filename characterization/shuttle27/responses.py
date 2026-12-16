"""Recompute the expected carrier stream independently from the released firmware."""

import json
from hashlib import sha256

from bench.fourway import wires
from manufacturing.records import digest, require

from . import assemble, inputs, simulation

HERE = inputs.HERE
FULL = "5fc2b093ef87b403e4b9e197ce3f56b749edbdf24418f0fad8b2fc5a4504b80a"


def verify():
    inputs.snapshot()
    body = (HERE / "full.json").read_bytes()
    info = json.loads(body)
    require(
        digest(body) == FULL
        and info["fixture"] == simulation.REG == digest(assemble.REGISTRY.read_bytes())
        and info["probe"] == digest(simulation.probe())
        and info["bench"] == digest((HERE / "tb.sv").read_bytes())
        and info["evidence"] == "logic_simulation"
        and info["approved"]
        is info["physical"]
        is info["timing_model"]
        is info["occupied"]
        is info["quick"]
        is False,
        "carrier scope",
    )
    top = sha256(b"CENSUS 1024 320 704 1 1\nCONTROLS 256 256\n")
    for idx, key in enumerate(("four", "exchange4")):
        item = info["inputs"][key]
        tx, expected, stats = wires.vectors(key)
        require(
            digest(tx) == item["stimulus"]
            and item["catalog"] == stats["catalog"]
            and item["reads"] == stats["read_bytes"] == 302848
            and item["edges"] == stats["edges"] == 23660
            and item["packets"] == stats["tests"] == 1183
            and item["actions"] == stats["actions"] == 327691,
            "commands or counts",
        )
        h = sha256()
        for line in expected.splitlines(keepends=True):
            kind, record = line.split(b" ", 1)
            stamped = b"%s %d %s" % (kind, idx, record)
            top.update(stamped)
            h.update(stamped)
        require(h.hexdigest() == item["replies"], "independent readout")
    top.update(b"END OK\n")
    for version in ("source", "routed"):
        require(
            info["outputs"][version]
            == dict(clean=top.hexdigest(), **simulation.FAULTS),
            "unknown HDL outcome",
        )
    print("Verified both response digests", top.hexdigest())
    return info


if __name__ == "__main__":
    verify()
