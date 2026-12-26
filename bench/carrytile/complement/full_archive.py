"""Recover the complete changing-bit experiment from content-addressed readouts."""

import json

from bench.carrytile.targets import drive as inject
from manufacturing.records import digest, formatted, require

from . import archive, routes, sweep

PINS = {
    "six": {
        "run": "51981699334",
        "commit": "79284398c86c43b07d05ce83151a8b97e8913669",
        "manifest_sha256": "c02748afb621b9adde2666504742c09614b4e60f8276a2061eea95b4958901c4",
    },
    "transfer": {
        "run": "51981638125",
        "commit": "f2feac979a409e1f66387e9bbf385947ba86b0cc",
        "manifest_sha256": "a94ac4b91f974ff6cd636136f6ae9dfd812895f90f5583d4d47dc660f5e82437",
    },
}
SOURCE = "2e0513f6865f58e562ded4f253f972278cac06e8"
NAMES = ("reads.bin", "faults.bin", "full.json")
DIR = archive.DIR / "all-bits"


def read(group, *, raw=False, fetch=False, record=False, root=DIR):
    expected = {
        archive.PREFIX + mode + "-" + name
        for name in NAMES
        for mode in routes.GROUPS[group]
    }
    return archive.recover(
        PINS[group],
        "tile-all-" + group,
        SOURCE,
        expected,
        group,
        root,
        raw,
        fetch,
        record,
        binary_root=root.parent,
    )


def check(group, mode, data, previous, program):
    normal, faults, body = (data[mode + "-" + name] for name in NAMES)
    doc = json.loads(body)
    first = json.loads(previous[mode + "-result.json"])
    meta = doc["observer"]
    archive.cell_inputs(meta)
    names = doc["instances"]
    expected = {
        "schema": "sv-every-bit-v1",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "mode": mode,
        "group": group,
        "freeze": sweep.EXPECTED,
        "published": sweep.PUBLISHED,
        "net": first["net"],
        "instances": first["instances"],
        "observer": meta,
        "normal": digest(normal),
        "faults": digest(faults),
    }
    require(
        body == formatted(expected)
        and first["group"] == group
        and first["mode"] == mode
        and names == first["instances"]
        and len(set(names)) == len(names) == 64
        and normal == previous[mode + "-reads.bin"],
        "wrong layout, changed cell names or different ordinary response",
    )
    inputs = dict(first["simulator"]["sha256"])
    inputs.update({k: digest(buf) for k, buf in program.items()})
    require(
        meta["sha256"] == inputs
        and doc["net"] == inputs["chip.v"]
        and inputs["terminals.vh"] == digest(inject.terminals(names)),
        "wrong register order or observer input",
    )
    return doc, normal, faults
