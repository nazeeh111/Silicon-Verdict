"""Preserve the original build products and test every isolated branch."""

import argparse
import json
import re
from pathlib import Path

from asic.carryline import repaired
from asic.deployment.delivery import provenance
from characterization.library import verify
from characterization.paired.search import SDF
from manufacturing.records import check, formatted, from_zip, tree

from . import proof, stage
from .stage import HERE, TOP, digest, require

SOURCE = "2a606568ee650fb24429518933055dc4456baa37"
LOCK = "7ec30ac01b7452627014131717c851bb2681f570550ae2d8d3f3fb825d2bbdd0"
RUNS = {"carryspan": "50573071939", "carryflipspan": "50573083177"}
RECORDS = HERE / "records"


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
    return isolated(mode, pin, fetch, stage, LOCK, proof.prove)[0]


def isolated(mode, pin, fetch, project_spec, registration, prove, *, fault_check=None):
    """Apply identical electrical, archive and clock checks to all isolated sizes."""
    require(
        project_spec.LOCK.read_bytes() == project_spec.manifest()
        and digest(project_spec.LOCK.read_bytes()) == registration,
        "different study registration",
    )
    locked = json.loads(project_spec.LOCK.read_bytes())
    repeated = "designs" in locked
    single = not repeated and project_spec is not stage
    spec = locked["designs" if repeated else "inputs"][mode]
    target = (
        spec["target_density"]
        if repeated
        else (spec.get("target_density", 76) if single else 64)
    )
    lanes = 8 if repeated else (2 if single else 4)
    count = 32 * lanes + 78
    require(len(spec["methods"]) == lanes, "wrong lane count")
    tiles = {2: "1x1", 4: "1x2", 8: "2x2"}[lanes]
    meta, files, archive = provenance(
        pin, tree(pin["evidence"], fetch), tree(pin["kit_tree"], fetch)
    )
    project = project_spec.files(mode)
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
        project_spec.SIGNATURE.encode() in files["gatelevel/results.xml"],
        "different gate test",
    )
    fault = fault_check(mode, files) if repeated else {"violations": 0}
    passed = check(
        meta,
        files,
        gate_count=project_spec.CHECKS,
        expected_fanout_faults=fault["violations"],
        gate_trials=project_spec.CASES,
    )
    area = (419.52 if repeated else 202.08) * (154.98 if single else 313.74)
    require(f'tiles: "{tiles}"' in project["info.yaml"], "wrong dimensions")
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
    for key, (corner, _) in SDF.items():
        text = files[f"reports/55-openroad-stapostpnr/nom_{corner}/checks.rpt"]
        bad = [
            " ".join(line.split())
            for line in text.decode().splitlines()
            if "VIOLATED" in line
        ]
        expected = fault["reports"][key] if repeated else []
        require(bad == expected, "unresolved timing check " + corner)
    relation = prove(net.decode(), mode)
    topology = relation.pop("topology")
    require(
        relation["registers"] == count and len(topology["state"]) == count, "state size"
    )
    require(
        b"set_max_fanout 10.0000" in sdc
        and json.loads(original["src/config.json"])["PL_TARGET_DENSITY_PCT"] == target,
        "different controls",
    )
    census = {
        k: [
            v.count(b"(INTERCONNECT "),
            v.count(b"(IOPATH "),
            v.count(b"(SETUP "),
            v.count(b"(WIDTH (posedge CLK") + v.count(b"(WIDTH (negedge CLK"),
        ]
        for k, v in sdf.items()
    }
    require(
        len({tuple(k) for k in census.values()}) == 1
        and all(row[2:] == [2 * count] * 2 for row in census.values()),
        "SDF coverage",
    )
    report = {
        **passed,
        "schema": {
            2: "sv-carrytile-delivery-1",
            4: "sv-carryspan-delivery-1",
            8: "sv-carryjoint-delivery-1",
        }[lanes],
        "pin": pin,
        "tiles": tiles,
        "qualified_for_hardware": False,
        "approved_for_submission": False,
        "physical": False,
        "decision": "HOLD",
        "fanout": fault,
        "electrical_exception": bool(fault["violations"]),
        "plan": project_spec.PLAN,
        "projects": registration,
        "net_sha256": digest(net),
        "sdc_sha256": digest(sdc),
        "kit_sha256": digest(archive),
        "sdf_sha256": {k: digest(v) for k, v in sdf.items()},
        "registers": topology,
        "relation": relation,
        "sdf_records": census,
        "logic_cells": metrics["design__instance__count__stdcell"],
        "cell_utilization": metrics["design__instance__utilization__stdcell"],
        "methods": spec["methods"],
        "gate_result": project_spec.SIGNATURE,
    }
    return (report, net, sdc, spef, sdf), files


def read(mode, fetch=False):
    body = (RECORDS / (mode + ".json")).read_bytes()
    batch = inspect(mode, json.loads(body)["pin"], fetch)
    require(formatted(batch[0]) == body, "changed archived result")
    return batch


def bind():
    require(not any((RECORDS / (k + ".json")).exists() for k in RUNS), "record exists")
    outputs = {}
    for mode, run in RUNS.items():
        doc, *_ = inspect(mode, repaired.pin(mode, SOURCE, run))
        print(mode, doc["gds_sha256"], doc["registers"]["repair_delays"], flush=True)
        outputs[mode] = formatted(doc)
    RECORDS.mkdir(exist_ok=True)
    for key, body in outputs.items():
        with (RECORDS / (key + ".json")).open("xb") as file:
            file.write(body)


def extract(mode, folder, fetch=False):
    info = json.loads((RECORDS / (mode + ".json")).read_bytes())
    verify_pin(mode, info["pin"])
    project = stage.files(mode)
    require(digest(stage.manifest()) == LOCK, "changed sources")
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
    (folder / "TRACE-LICENSE").write_bytes(
        (stage.original.UPSTREAM / "upstream/LICENSE").read_bytes()
    )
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
    verify(args.fetch)
    if args.bind:
        bind()
        raise SystemExit(0)
    if args.extract:
        require(not args.extract.exists(), "directory exists")
    for name in RUNS:
        read(name, args.fetch)
        if args.extract:
            extract(name, args.extract / name)
    print("Verified both isolated layouts, including full state equivalence. HOLD.")
