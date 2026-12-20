"""Recheck exact two-lane GDS controls under the dated 27a PDK fork."""

import argparse
import json
from pathlib import Path

from asic.carryline import device_checks
from asic.carrytile import devices
from characterization.shuttle27 import process, technology
from manufacturing import dsp_pex
from manufacturing.devices import drc, run, schematic
from manufacturing.devices.sources import GATES, GDS, PNL, compare_logic
from manufacturing.extraction import probe
from manufacturing.panels import extract
from manufacturing.records import TOP, digest, formatted, require

from . import geometry as geo

JOB = "process-tile-carrier"
ALTERNATE = "edge-carryflipbase"
OUT = process.OUT.parent / "tile-edge"
REPORTS = OUT / "reports"
PREFIX = "audit/carrier27/tile-edge/reports/"
FIXED = tuple("manual-" + m for m in geo.CASES)
ALL = FIXED + (ALTERNATE,)


def setup(key, fetch=False, solve=False):
    require(key in ALL, "unregistered process check")
    mode = key.split("-", 1)[1]
    base = geo.original(mode, fetch)
    files, run_id, counts, report, doc, _, streams = base
    kind = "manual-" + mode
    folder = extract.stage(kind)[1]
    target = device_checks.RECORDS / mode
    payload = {k: (target / k).read_bytes() for k in device_checks.FILES}
    bind = device_checks.bind(mode, payload, devices.PINS, devices.REVISION)
    prior = {
        "inventory": json.loads(payload["inventory.json"]),
        "devices": {
            "bare": json.loads(payload["deep.json"])["results"],
            "filler": json.loads((folder / "comparisons.json").read_bytes()),
        },
        "drc": {
            "bare": process.fields(json.loads(payload["drc.json"]), process.DRC_KEYS),
            "filler": process.fields(doc["copy"]["rules"], process.DRC_KEYS),
        },
        "pex": report["records"],
    }
    inv = prior["inventory"]
    require(
        inv["gds_sha256"] == bind["gds"] == digest(files[GDS])
        and inv["pnl_sha256"] == digest(files[PNL])
        and inv["revision"] == technology.REVISIONS[0]
        and inv["devices_with_multiplicity"] == counts
        and prior["drc"]["filler"]["markers"] == 0,
        "reference inputs",
    )
    selection = None
    if key == ALTERNATE:
        if solve:
            selection = geo.regenerate(base, REPORTS)
            streams = geo.replay(base, REPORTS)[2]
        else:
            selection, _, streams = geo.replay(base)
    require(files[GDS] == streams["bare"], "wrong baseline stream")
    header = {
        "schema": "sv-tile-carrier-check-1",
        "plan": geo.PLAN,
        "design": key,
        "top": TOP,
        "source_run": run_id,
        "technology": technology.PIN,
        "source_pdk": technology.REVISIONS[0],
        "checked_pdk": technology.REVISIONS[1],
        "prior_extraction": extract.PINS[kind],
        "original_device_manifest": bind["manifest_sha256"],
        "klayout": run.TOOL,
        "lvs_deck": run.DECK,
        "spice": schematic.SPICE,
        "cdl": schematic.CDL,
        "magic": probe.MAGIC,
        "technology_scripts": probe.PINS,
        "probe": digest((probe.HERE / "probe.tcl").read_bytes()),
        "selection": digest(formatted(selection)) if selection else None,
        "streams": {k: digest(b) for k, b in streams.items()},
        "netlists": {k: digest(files[k]) for k in (PNL, GATES)},
        "physical": False,
        "integrated": False,
        "approved": False,
        "decision": "HOLD",
    }
    return header, files, streams, prior


def check_layout(path, files, raw, prior, tools, carrier, variant):
    deck, spice, cdl, _ = tools
    ref = prior["inventory"]
    require(
        compare_logic(files[PNL], files[GATES], schematic.schematic_library(spice, cdl))
        == ref["instances"],
        "different gate population",
    )
    inventory = schematic.stage(
        files[PNL],
        raw,
        spice,
        cdl,
        path,
        expected_counts=ref["devices_with_multiplicity"],
    )
    inventory["revision"] = technology.REVISIONS[1]
    tests = {key: run.compare(deck, path, "deep", key) for key in schematic.FAULTS}
    rules = path / "rules"
    rules.mkdir()
    result = drc.run_deck(
        "tile",
        carrier.resolve(),
        rules,
        "carrier27",
        raw,
        diagnostic=variant == "filler",
    )
    return {
        "inventory": inventory,
        "devices": tests,
        "drc": process.fields(result, process.DRC_KEYS),
    }


def perform(key, fetch=True):
    REPORTS.mkdir(parents=True, exist_ok=False)
    header, files, streams, prior = setup(key, fetch=fetch, solve=True)
    fork = Path("build/pdk27")
    tools = process.tools(Path("build/ihp"), fork, Path("build/tool"))
    layouts = {}
    for variant in process.KINDS:
        row = check_layout(
            (OUT / variant).resolve(),
            files,
            streams[variant],
            prior,
            tools,
            fork,
            variant,
        )
        layouts[variant] = row
        (REPORTS / (variant + "-checks.json")).write_bytes(formatted(row))
        print(
            variant,
            row["drc"]["violations"],
            {k: v["match"] for k, v in row["devices"].items()},
            flush=True,
        )
    records, totals = {}, {}
    for name, raw in streams.items():
        _, records[name], totals[name] = dsp_pex.extract(name, raw, tools[-1], REPORTS)
    result = {
        **header,
        "layouts": layouts,
        "networks": records,
        "numeric": extract.quantify(totals),
        "spelling": dsp_pex.scores(totals),
    }
    result["comparison"] = process.analyze(result, prior)
    (REPORTS / "comparison.json").write_bytes(formatted(result))
    print("CHECK", key, result["comparison"], flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("design", choices=ALL)
    ap.add_argument("--inputs", action="store_true")
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()
    if args.inputs:
        metadata = setup(args.design, fetch=not args.offline)[0]
        print(metadata["design"], metadata["streams"])
    else:
        perform(args.design, not args.offline)
