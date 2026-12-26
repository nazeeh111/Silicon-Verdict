"""Verify both original builds at a 78% target, without authorizing submission."""

import argparse
import json
from pathlib import Path

from asic.carryjoint.placement import locate
from asic.carryline.stage import UPSTREAM
from asic.carryspan.delivery import isolated
from characterization.library import verify
from manufacturing.records import digest, formatted, require, tree

from ..proof import prove
from . import stage

LOCK = "d689d3ac007f258754e4d509b0d995627efff6fd1846cc8b237a20c0a803a8ff"
SOURCE = "daa6c81c4c0bf7edc95c432e598eca272316a12d"
PINS = {
    "carrybase": {
        "mode": "carrybase",
        "run": "51932029378",
        "revision": "daa6c81c4c0bf7edc95c432e598eca272316a12d",
        "kit_tree": "c48274f58cee0164dd7b223d3ca92ee5a587d9d5",
        "evidence": "7d2a745e0602d23d1141a25a6c03dbbaa97785b6",
        "manifest_sha256": "ad3a96101b0144cecc0bbd3d9b1c7033b61372389a9a35a6b2a818eaed959ac9",
    },
    "carryflipbase": {
        "mode": "carryflipbase",
        "run": "51932115184",
        "revision": "daa6c81c4c0bf7edc95c432e598eca272316a12d",
        "kit_tree": "ebb4da11b896678ff7e7119d32cdf57bc1bce9f9",
        "evidence": "52d72ae4688f1e2ec4e6d39d77174e1af9acf06c",
        "manifest_sha256": "d8e5db1b30c4c5dbe03168652b85dac0f146bf9614a677b8afee4b61f0acba3e",
    },
}
KITS = {
    "carrybase": "07a7bbeff7ae7e3dce5971bb7189557e1390457e2758cafabcd349e1c1e1cccf",
    "carryflipbase": "4db6cbf0c23cc31b927180d11b841330a2905c40e48711414bd36c5eae0fc2d2",
}


def validate(mode, pin):
    require(
        mode in stage.MODES
        and pin == PINS[mode]
        and pin["mode"] == mode
        and pin["revision"] == SOURCE,
        "build identity",
    )
    data = stage.manifest()
    require(
        digest(data) == LOCK
        and data == stage.LOCK.read_bytes()
        and json.loads(data)["inputs"][mode]["target_density"] == stage.TARGET == 78,
        "wrong placement experiment",
    )


def inspect(mode, fetch=False):
    require(mode in PINS, "unknown mode")
    pin = PINS[mode]
    validate(mode, pin)
    return verified(mode, pin, fetch, stage, LOCK, KITS[mode])


def verified(mode, pin, fetch, project, registration, kit):
    """Use one set of physical observations and controls for both requests."""
    bundle, files = isolated(mode, pin, fetch, project, registration, prove)
    report, net, *_ = bundle
    require(
        report["kit_sha256"] == kit
        and report["decision"] == "HOLD"
        and report["physical"]
        is report["approved_for_submission"]
        is report["qualified_for_hardware"]
        is False,
        "kit or decision",
    )
    report.update(mode=mode, applied_max_fanout=10, target_density=project.TARGET)
    report["placement"] = locate(
        files[f"final/def/{project.TOP}.def"],
        net,
        report["registers"],
        report["methods"],
    )
    return bundle, files


def extract(mode, folder, info):
    """Use only an already verified original archive. Never rewrite GDS or ZIP."""
    validate(mode, info["pin"])
    export(mode, folder, info, stage, KITS[mode])


def export(mode, folder, info, project, kit):
    blob = tree(info["pin"]["kit_tree"])["tt_submission.zip"]
    require(
        digest(blob) == info["kit_sha256"] == kit and info["decision"] == "HOLD",
        "archive identity",
    )
    folder.mkdir(parents=True, exist_ok=False)
    project.write(mode, folder / "project")
    (folder / "tt_submission.zip").write_bytes(blob)
    (folder / "TRACE-LICENSE").write_bytes((UPSTREAM / "upstream/LICENSE").read_bytes())
    (folder / "review.json").write_bytes(formatted(info))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument(
        "--extract",
        type=Path,
        help="restore both original review kits into a new directory",
    )
    args = cli.parse_args()
    verify(args.fetch)
    if args.extract:
        require(not args.extract.exists(), "output exists")
    for mode in stage.MODES:
        bundle, _ = inspect(mode, args.fetch)
        info = bundle[0]
        if args.extract:
            extract(mode, args.extract / mode, info)
        print(mode, info["gds_sha256"], info["gate_result"], info["decision"])
