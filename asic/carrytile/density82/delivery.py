"""Restore the original paired 82% archives only after complete verification."""

import argparse
from pathlib import Path

from characterization.library import verify
from manufacturing.records import digest, require

from ..density78 import delivery as first
from . import stage

SOURCE = "928191c4976d4690b3a7280773406717eb3999ac"
LOCK = "43a82d3f88773126853ec3eefa736efb040d7976299763a300d00c28a03bffc0"
PINS = {
    "carrybase": {
        "mode": "carrybase",
        "run": "51947985947",
        "revision": "928191c4976d4690b3a7280773406717eb3999ac",
        "kit_tree": "9a852a86a072e6308988f5795fb9b746ac2c49d7",
        "evidence": "ba935394301fa140a40eaeb22673b1ea1afce4fe",
        "manifest_sha256": "b5102e0480afd12005997b6c2b54fe62b0ac7a9e180ee6857a71ae831afe7834",
    },
    "carryflipbase": {
        "mode": "carryflipbase",
        "run": "51948036082",
        "revision": "928191c4976d4690b3a7280773406717eb3999ac",
        "kit_tree": "3ad8eac605d4867111d4494dbbef6d4a9e63920f",
        "evidence": "63361a95e1787fe91ec891538462744cc6635f11",
        "manifest_sha256": "2ec6cbe0e8a2a1c13d709467b3477d5fba5dcecae3f7712ed20e4c5a1729cc76",
    },
}
KITS = {
    "carrybase": "f37f4b604e0bbb52673da12f379a86ca61778e2ead155563435825088417c0ba",
    "carryflipbase": "3ad86e7e18871edfcdbdc62ac746e63ee0208b08b657c8883d06c4d32c501927",
}


def validate(mode, pin):
    require(
        mode in stage.MODES
        and pin == PINS[mode]
        and pin["mode"] == mode
        and pin["revision"] == SOURCE,
        "build identity",
    )
    actual = stage.manifest()
    require(
        stage.TARGET == 82
        and actual == stage.LOCK.read_bytes()
        and digest(actual) == LOCK,
        "experiment identity",
    )


def inspect(mode, fetch=False):
    require(mode in PINS, "unknown mode")
    validate(mode, PINS[mode])
    return first.verified(mode, PINS[mode], fetch, stage, LOCK, KITS[mode])


def extract(mode, folder, doc):
    validate(mode, doc["pin"])
    first.export(mode, folder, doc, stage, KITS[mode])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument(
        "--extract",
        type=Path,
        help="restore original kits and source in an empty directory",
    )
    opt = cli.parse_args()
    verify(opt.fetch)
    if opt.extract:
        require(not opt.extract.exists(), "output exists")
    for mode in stage.MODES:
        bundle, _ = inspect(mode, opt.fetch)
        if opt.extract:
            extract(mode, opt.extract / mode, bundle[0])
        print(
            mode,
            bundle[0]["gds_sha256"],
            bundle[0]["gate_result"],
            bundle[0]["decision"],
        )
