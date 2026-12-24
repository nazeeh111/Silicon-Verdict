"""Verify the three public relocated panel runs, their complete byte streams and all control logs."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from asic.recurrence import archives
from bench.carrytile.targets import archive
from manufacturing.records import digest, formatted, require, tree

from .. import checker, independent, panel, simulation
from . import capacity, carrier, harness, scan, verify

HERE = Path(__file__).resolve().parent
RECORD = HERE / "executions.json"
FOLDER = "audit/tt560/relocated/public/"
SOURCE = "46bbc5ade82067daa215257aa65da28d46b0dc6f"
PINS = {
    "ideal": [
        "51594156719",
        "b631032714648ee1cdfa2f49f911ae0fba7e09ca",
        "d06bc2416b3b960961bfd29ad416a174ceecd98bb2b6251c81f6085c4d6309d4",
    ],
    "cells": [
        "51594182322",
        "e984e2b1c2e8a282630a1309164635298e00ffca",
        "07930821af8ff04e384b255f6c3c426ed11703829c2bb89426891abc17d00886",
    ],
    "routed": [
        "51594204110",
        "42552b1027b9d467e12c1920b0f1c22c2335df5c",
        "5c1fda642afb25278888283c391f2c3af92dc2c9a78a303701cf062994fe4989",
    ],
}
ASSEMBLY = "3e9d5ab930a9d6a26f33f7eda4432e6a3341e45e895a945ab277e6d3564e7e82"
LOGS = "f4847e41b8bf2996727d90b4ec5122c283b885aa9dc067cdfbf2758d8dbe7a4b"
NATIVE = {
    "tt_defs.vh": checker.NATIVE["native-tt_defs.vh"],
    "tt_user_module.v": "858c7dfba9c66b45956538e16d91a6638fabc0938732852573e1bf9f673e6f56",
}
FLAGS = {"physical": False, "approved": False, "assigned": False, "decision": "HOLD"}


def stage(model):
    require(model in PINS, "model")
    return "shuttle-relocate-" + model


def manifest(model, receipt):
    run, commit, proof = PINS[model]
    meta = archives.check(receipt, stage(model))
    require(
        receipt["pin"] == {"run": run, "commit": commit, "manifest_sha256": proof}
        and meta["head_sha"] == SOURCE
        and digest(formatted(meta)) == proof
        and meta["artifacts"][0]["selected"] == 4,
        "foreign or edited archive",
    )
    return meta["files"]


def identity(body):
    rows = body["cases"]
    require(
        tuple(r["address"] for r in rows) == capacity.ADDRESSES
        and tuple(r["address"] for r in rows[:6]) == scan.ADDRESSES
        and tuple(r["name"] for r in rows[:6]) == scan.NAMES
        and tuple(r["side"] for r in rows) == capacity.SIZES,
        "layout order or selector changed",
    )
    # Only the first reflected pair moved. Recheck the field-level source,
    # gate identity and lane order of every block against the original study.
    restored = [
        {**row, "address": old}
        for row, (old, _, _) in zip(rows, independent.PANELS, strict=True)
    ]
    independent.assemble(restored)
    require(
        body["registration"] == capacity.REGISTERED
        and body["study"] == capacity.PLAN
        and body["placement"] == verify.REPORT
        and body["previous"] == simulation.ASSEMBLY
        and digest(formatted(body)) == ASSEMBLY,
        "different relocated assembly",
    )
    for k, v in FLAGS.items():
        require(body[k] == v and type(body[k]) == type(v), "evidence class")


def controls(phases):
    require(set(phases) == set(harness.CONTROL), "missing experiment")
    for key, logs in phases.items():
        require(
            set(logs) == {str(n) for n in range(1 + len(harness.CONTROL[key]))},
            "control coverage",
        )
        for fault, log in logs.items():
            lines = log["lines"]
            require(
                lines
                and digest(("\n".join(lines) + "\n").encode("ascii")) == log["sha256"],
                "log bytes",
            )
            harness.check_messages(key, int(fault), log["exit"], lines)
    require(digest(formatted(phases)) == LOGS, "archived transcript changed")


def expected_streams():
    # Lossless copies already retained as independent experiments. The two
    # arithmetic readers validate their contents without relying on the driver.
    v = (checker.ROOT / "routed/observed.bin").read_bytes()
    _, files = archive.contents()
    return {"observed.bin": v, "preload.bin": files["normal.bin.gz"] * 6}


def validate(doc, *, raw=False, fetch=False, build=False):
    require(
        (not fetch or raw) and set(doc) == {"assembly", "phases", "receipts"},
        "record fields or fetch",
    )
    require(set(doc["receipts"]) == set(panel.MODELS) == set(PINS), "model coverage")
    identity(doc["assembly"])
    controls(doc["phases"])
    streams = expected_streams()
    if build:
        with TemporaryDirectory() as tmp:
            edited, base, expanded = carrier.build(Path(tmp) / "carrier", fetch)
            require(
                edited == doc["assembly"]
                and streams == {"observed.bin": base, "preload.bin": expanded},
                "different rebuilt panel or challenge",
            )
    small = independent.validate(streams["observed.bin"])
    counts = scan.validate(streams["preload.bin"])
    files = {"assembly.json": formatted(doc["assembly"]), **streams}
    hashes = {name: digest(blob) for name, blob in files.items()}
    require(
        doc["assembly"]["expected"]
        == {"original": hashes["observed.bin"], "preloads": hashes["preload.bin"]},
        "different assembly expectations",
    )
    for name, receipt in doc["receipts"].items():
        meta = manifest(name, receipt)
        observation = {
            **FLAGS,
            "assembly": ASSEMBLY,
            "schema": "sv-relocation-1",
            "registered": capacity.REGISTERED,
            "compiler": checker.VERSION,
            "files": hashes,
            "native": NATIVE,
            "model": name,
            "phases": doc["phases"],
        }
        synth = {
            FOLDER + k: v
            for k, v in {**files, "observation.json": formatted(observation)}.items()
        }
        require(
            {k: digest(v) for k, v in synth.items()} == meta, "different public object"
        )
        if raw:
            blobs = archives.raw(receipt, stage(name), fetch)
            require(blobs == synth, "raw file mismatch")
            require(
                independent.validate(blobs[FOLDER + "observed.bin"]) == small
                and scan.validate(blobs[FOLDER + "preload.bin"]) == counts,
                "raw arithmetic mismatch",
            )
    return counts


def collect(fetch=False):
    receipts = {}
    for name, (run, commit, _) in PINS.items():
        if fetch:
            tree(commit, True)
        receipt, files = archives.seal(run, commit, stage(name))
        manifest(name, receipt)
        receipts[name] = receipt
        if name == "ideal":
            doc = {
                "assembly": json.loads(files[FOLDER + "assembly.json"]),
                "phases": json.loads(files[FOLDER + "observation.json"])["phases"],
                "receipts": receipts,
            }
    validate(doc, raw=True)
    with RECORD.open("xb") as out:
        out.write(formatted(doc))


def load():
    buf = RECORD.read_bytes()
    doc = json.loads(buf)
    require(formatted(doc) == buf, "noncanonical record")
    return doc


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--admit", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument(
        "--raw",
        action="store_true",
        help="compare all four original files in each archive",
    )
    cli.add_argument(
        "--fetch", action="store_true", help="retrieve the pinned commits for --raw"
    )
    cli.add_argument(
        "--rebuild",
        action="store_true",
        help="also regenerate the eight-module assembly",
    )
    x = cli.parse_args()
    if x.admit:
        collect(x.fetch)
    counts = validate(load(), raw=x.raw, fetch=x.fetch, build=x.rebuild)
    print(
        "Three public models. Each passed 384 reference trials, 7 negative controls and",
        counts,
    )
    print("Digital simulation. No block allocation or device measurement. HOLD")


if __name__ == "__main__":
    main()
