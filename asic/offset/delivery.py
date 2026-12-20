"""Join the three successful runs to the exact, pre-registered project exports."""

import argparse
import json
import re
import subprocess
from pathlib import Path

from asic.deployment.delivery import provenance
from characterization.paired.search import SDF
from manufacturing.records import check, formatted, from_zip, tree

from . import stage
from .census import census
from .stage import HERE, TOP, digest, require

SOURCE = "fbdf0ccecbcfdad1bddb445ab0ce29524438015d"
LOCK = "a4ec7db9878ca4c501abb724b5879f38362f0937b5155d7c50e002cdaf2c14d0"
RUNS = {
    "offset": "50553544789",
    "offsetwide": "50553999371",
    "offsetswapwide": "50554007023",
}
RECORDS = HERE / "records"


def anchor(mode, run):
    def published(kind):
        return subprocess.check_output(
            ["git", "rev-parse", "--verify", f"origin/codex/{kind}-{run}"],
            cwd=stage.ROOT,
            text=True,
        ).strip()

    facts = published("evidence")
    return {
        "evidence": facts,
        "kit_tree": published("kit"),
        "revision": SOURCE,
        "run": run,
        "manifest_sha256": digest(tree(facts)["manifest.json"]),
        "mode": mode,
    }


def verify_pin(mode, pin):
    require(
        mode in RUNS
        and pin["mode"] == mode
        and pin["revision"] == SOURCE
        and pin["run"] == RUNS[mode]
        and all(re.fullmatch("[0-9a-f]{40}", pin[k]) for k in ("evidence", "kit_tree"))
        and pin["kit_tree"] != pin["evidence"]
        and re.fullmatch("[0-9a-f]{64}", pin["manifest_sha256"]),
        "different build identity",
    )


def inspect(mode, pin, fetch=False):
    verify_pin(mode, pin)
    require(
        stage.LOCK.read_bytes() == stage.freeze()
        and digest(stage.LOCK.read_bytes()) == LOCK,
        "different study registration",
    )
    meta, files, archive = provenance(
        pin, tree(pin["evidence"], fetch), tree(pin["kit_tree"], fetch)
    )
    project = stage.files(mode)
    original = from_zip(archive)
    for key in [
        "src/project.v",
        "src/config.json",
        "info.yaml",
        "LICENSE",
        "docs/info.md",
    ]:
        require(original[key] == project[key].encode(), "changed input " + key)
    for key, data in files.items():
        if key.startswith("submission/"):
            require(original["tt_" + key] == data, "changed output " + key)
    require(
        stage.SIGNATURE.encode() in files["gatelevel/results.xml"],
        "different gate test",
    )
    passed = check(meta, files, gate_count=stage.CASES * 29, gate_trials=stage.CASES)
    wide = mode.endswith("wide")
    area = 202.08 * (313.74 if wide else 154.98)
    require(abs(passed["area_um2"] - area) < 0.5, "die outline")
    net = files["submission/" + TOP + ".v"]
    spef = files["submission/" + TOP + ".nom.spef"]
    sdc = files["final/sdc/" + TOP + ".sdc"]
    require(
        b"-period 125.0000" in sdc
        and b"set_clock_uncertainty 0.2500" in sdc
        and sdc.count(b"create_clock ") == 1,
        "wrong clock contract",
    )
    sdf = {
        k: files[f"final/sdf/nom_{corner}/{TOP}__nom_{corner}.sdf"]
        for k, (corner, _) in SDF.items()
    }
    metrics = json.loads(files["final/metrics.json"])
    report = {
        **passed,
        "schema": "sv-offset-delivery-1",
        "pin": pin,
        "tiles": "1x2" if wide else "1x1",
        "qualified_for_hardware": False,
        "approved_for_submission": False,
        "physical": False,
        "decision": "HOLD",
        "plan": stage.PLAN,
        "projects": LOCK,
        "net_sha256": digest(net),
        "sdc_sha256": digest(sdc),
        "kit_sha256": digest(archive),
        "sdf_sha256": {k: digest(v) for k, v in sdf.items()},
        "registers": census(net.decode()),
        "logic_cells": metrics["design__instance__count__stdcell"],
        "cell_utilization": metrics["design__instance__utilization__stdcell"],
        "methods": [stage.METHODS[i] for i in stage.positions(mode)],
        "gate_result": stage.SIGNATURE,
    }
    return report, net, sdc, spef, sdf


def read(mode, fetch=False):
    body = (RECORDS / (mode + ".json")).read_bytes()
    batch = inspect(mode, json.loads(body)["pin"], fetch)
    require(formatted(batch[0]) == body, "changed archived result")
    return batch


def bind():
    require(not any((RECORDS / (k + ".json")).exists() for k in RUNS), "record exists")
    outputs = {}
    for mode, run in RUNS.items():
        doc, *_ = inspect(mode, anchor(mode, run))
        print(mode, doc["gds_sha256"], doc["registers"]["hold_delay_cells"], flush=True)
        outputs[mode] = formatted(doc)
    RECORDS.mkdir(exist_ok=True)
    for key, body in outputs.items():
        with (RECORDS / (key + ".json")).open("xb") as file:
            file.write(body)


def extract(mode, folder, fetch=False):
    info = json.loads((RECORDS / (mode + ".json")).read_bytes())
    verify_pin(mode, info["pin"])
    project = stage.files(mode)
    require(digest(stage.freeze()) == LOCK, "changed sources")
    blob = tree(info["pin"]["kit_tree"], fetch)["tt_submission.zip"]
    require(digest(blob) == info["kit_sha256"], "archive identity")
    folder.mkdir(exist_ok=False, parents=True)
    with (folder / "tt_submission.zip").open("xb") as out:
        out.write(blob)
    for name, value in project.items():
        path = folder / "project" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(value.encode())
    (folder / "review.json").write_bytes(formatted(info))
    print("HOLD", mode, "review material only", digest(blob))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--bind", action="store_true", help=argparse.SUPPRESS)
    action.add_argument(
        "--extract", type=Path, help="restore all inspection inputs in a new folder"
    )
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    if args.bind:
        bind()
    if args.extract:
        require(not args.extract.exists(), "directory exists")
    for name in RUNS:
        read(name, args.fetch)
        if args.extract:
            extract(name, args.extract / name)
    print("Verified all three builds, netlists and physical design records. HOLD.")
