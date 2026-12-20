"""Verify released device comparisons, their two controls, and every full-deck marker."""

import argparse
import json
import subprocess

from asic.accumulator.devices import audit
from manufacturing.records import REPOSITORY, TOP, digest, formatted, require, tree

from .devices import MODES, RECORDS, record

REVISION = "c69a0814b5091da7e393882525c70337d669aceb"
PINS = {
    "carryspan": ["50595378253", "07148e33f40760ab3c4d0d928dfca67119c6307d"],
    "carryflipspan": ["50595391328", "a026507a021cedf4a80839c7dfb1745e2188de4c"],
    "carryspace": ["50595399872", "1c8dafac4ddbaa7c22f1f9fccfe1dcbdacaca950"],
    "carryflipspace": ["50595410943", "16ec38eda1a2c23b2384f0e92d2d076e483a7abc"],
    "carrysquare": ["50595732149", "716b2ff5874b820eadcaaf46d7e4d807cf576520"],
    "carryflipsquare": ["50595739335", "f7c0cf97e29bf4994f0ac068c2a3fbf58a03a6cc"],
    "carryseven": ["50595746655", "d2a02ff46433004e77a481cd31388d5f0ecff179"],
    "carryflipseven": ["50595754179", "cb87277f0c1c2ca98879ed38ad30ebc127bb3b18"],
    "offset": ["50595762320", "5580c62bb345dd652ec576785cf448a3d103de84"],
    "offsetwide": ["50595770128", "6faa5374a9edb5d11a86734e0c4e9b022d9d3bfa"],
    "offsetswapwide": ["50595777166", "2542c6415d1bc9b55c1607455e42e585f36690ec"],
}
FILES = ("deep.json", "drc.json", "inventory.json", "manifest.json")
MARKERS = {k: {TOP: 1} for k in ("M2.j", "M3.j", "M4.j", "TM1.c")}


def fetch_set(pins=PINS):
    subprocess.run(
        [
            "git",
            "fetch",
            "--no-write-fetch-head",
            "--no-tags",
            REPOSITORY + ".git",
            *(h for _, h in pins.values()),
        ],
        check=True,
    )


def bind(mode, files, pins=PINS, revision=REVISION):
    manifest = json.loads(files["manifest.json"])
    run, h = pins[mode]
    if isinstance(revision, dict):
        require(set(pins) == set(revision), "incomplete device revisions")
        revision = revision[mode]
    require(
        manifest["run_attempt"] == 1
        and manifest["conclusion"] == "success"
        and manifest["path"] == ".github/workflows/accumulator-devices.yml"
        and manifest["head_sha"] == revision
        and manifest["html_url"] == REPOSITORY + "/actions/runs/" + run
        and [x["name"] for x in manifest["artifacts"]]
        == ["audit-accumulator-devices-" + revision]
        and manifest["files"] == {"audit/" + k: digest(files[k]) for k in FILES[:3]},
        "device evidence identity",
    )
    rules = json.loads(files["drc.json"])
    original, _ = record(mode)
    require(
        rules["design"] == "accumulator_" + mode
        and rules["gds"] == original["gds_sha256"]
        and rules["markers"] == 4
        and rules["violations"] == MARKERS
        and rules["checks"] == ["main", "antenna", "density", "sg13cmos5l_maximal"],
        "different block report",
    )
    return {
        "run": run,
        "archive": h,
        "manifest_sha256": digest(files["manifest.json"]),
        "gds": rules["gds"],
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "markers": rules["markers"],
    }


def check(capture=False, raw=False, fetch=False):
    require(set(MODES) == set(PINS), "different design count")
    return reports(PINS, REVISION, "index.json", capture, raw, fetch)


def reports(pins, revision, index, capture=False, raw=False, fetch=False):
    if fetch:
        fetch_set(pins)
    out = {}
    for mode, (_, h) in pins.items():
        where = RECORDS / mode
        if raw or capture or fetch:
            body = tree(h)
            files = {
                k: body[("audit/" if k != "manifest.json" else "") + k] for k in FILES
            }
            out[mode] = bind(mode, files, pins, revision)
            if capture:
                where.mkdir(exist_ok=True)
                for k, blob in files.items():
                    p = where / k
                    if p.exists():
                        require(p.read_bytes() == blob, "refuse replacement")
                    else:
                        with p.open("xb") as f:
                            f.write(blob)
            require(
                all((where / k).read_bytes() == v for k, v in files.items()),
                "different raw report",
            )
        else:
            out[mode] = bind(
                mode, {k: (where / k).read_bytes() for k in FILES}, pins, revision
            )
        audit(mode)
    target = RECORDS / index
    if capture and not target.exists():
        with target.open("xb") as file:
            file.write(formatted(out))
    require(target.read_bytes() == formatted(out), "different device freeze")
    print(
        f"{len(out)} hierarchical device matches, {2 * len(out)} rejected controls, {sum(v['markers'] for v in out.values())} full-deck density markers. HOLD."
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    opts = cli.add_mutually_exclusive_group()
    opts.add_argument("--capture", action="store_true", help=argparse.SUPPRESS)
    opts.add_argument("--raw", action="store_true")
    opts.add_argument("--fetch", action="store_true")
    check(**vars(cli.parse_args()))
