"""Run one independent copy through the carrier PDK and record all three networks."""

import argparse
from pathlib import Path

from characterization.shuttle27 import process, technology
from manufacturing import dsp_pex
from manufacturing.devices import drc, run, schematic
from manufacturing.devices.sources import PNL
from manufacturing.panels import extract
from manufacturing.records import digest, formatted, require

from . import audit, model

STAGE = "process-corners"
PREFIX = "audit/carrier27/corners/reports/"
REPORTS = process.OUT.parent / "corners" / "reports"
PANELS = {"four": "four", "exchange4": "exchange4", "edge-four": "rim"}


def measure(file):
    from klayout import db

    layout = db.Layout()
    layout.read(str(file))
    top = layout.top_cell()
    boundary = top.bbox()
    require(
        layout.dbu == 0.001
        and (boundary.left, boundary.bottom, boundary.right, boundary.top)
        == (0, 0, model.W, model.H),
        "database units or boundary",
    )

    def region(datatype):
        return db.Region(top.begin_shapes_rec(layout.layer(10, datatype))).merged()

    wires, fill, slits = region(0), region(22), region(24)
    return {
        "wire_nm2": wires.area(),
        "fill_nm2": fill.area(),
        "slits_nm2": slits.area(),
        "counted_nm2": ((wires + fill) - slits).merged().area(),
    }


def confirm(mode, header, checks, prior):
    rules = checks["rules"]
    previous = prior["drc"]["bare"]
    require(
        set(rules) == set(process.DRC_KEYS)
        and rules["gds"] == header["streams"]["filler"]
        and all(
            rules[k] == previous[k]
            for k in ("runner", "main_deck", "protocol", "tool", "checks")
        )
        and rules["runner_exit"] == int(rules["markers"] > 0)
        and rules["markers_present"] is (rules["markers"] > 0)
        and rules["markers"]
        == sum(sum(group.values()) for group in rules["violations"].values()),
        "missing rule check or mismatched geometry",
    )
    devices = checks["devices"]
    require(
        set(devices) == set(schematic.FAULTS)
        and all(
            type(row["match"]) is bool
            and row["layout_devices_before_simplification"] > 0
            for row in devices.values()
        ),
        "device comparison missing",
    )
    require(
        checks["inventory"]
        == {
            **prior["inventory"],
            "revision": technology.REVISIONS[1],
            "gds_sha256": header["streams"]["filler"],
        },
        "schematic or GDS inventory",
    )
    area = checks["area"]
    bare = model.SOURCES[audit.LAYOUTS[mode][0]]
    require(
        area
        == {
            "wire_nm2": bare,
            "fill_nm2": header["M2_nm2"] - bare,
            "slits_nm2": 0,
            "counted_nm2": header["M2_nm2"],
        },
        "KLayout area disagrees",
    )
    return {
        "reported_rules": rules["violations"],
        "device_matches": {k: v["match"] for k, v in devices.items()},
        "M2_nm2": area["counted_nm2"],
        "decision": "HOLD",
        "physical": False,
        "integrated": False,
    }


def perform(mode):
    carrier = Path("build/pdk27")
    design, header, streams = audit.selected(mode)
    deck, spice, cdl, rc = process.tools(Path("build/ihp"), carrier, Path("build/tool"))
    REPORTS.mkdir(exist_ok=False, parents=True)
    gds = streams["filler"]
    work = (REPORTS.parent / "check").resolve()
    prior = design.previous
    inventory = schematic.stage(
        design.files[PNL],
        gds,
        spice,
        cdl,
        work,
        expected_counts=prior["inventory"]["devices_with_multiplicity"],
    )
    inventory["revision"] = technology.REVISIONS[1]
    devices = {
        variant: run.compare(deck, work, "deep", variant)
        for variant in schematic.FAULTS
    }
    rules = work / "rules"
    rules.mkdir()
    verdict = drc.run_deck(
        "corners", carrier.resolve(), rules, "carrier27", gds, diagnostic=True
    )
    raw = rules / "diagnostic.gds"
    require(digest(raw.read_bytes()) == digest(gds), "checked geometry changed")
    checks = {
        "inventory": inventory,
        "devices": devices,
        "rules": process.fields(verdict, process.DRC_KEYS),
        "area": measure(raw),
    }
    (REPORTS / "checks.json").write_bytes(formatted(checks))
    status = confirm(mode, header, checks, prior)
    print("LAYOUT", mode, digest(gds), status, flush=True)
    rows = {}
    values = {}
    for name, data in streams.items():
        _, rows[name], values[name] = dsp_pex.extract(name, data, rc, REPORTS)
    result = {
        "header": header,
        "status": status,
        "networks": rows,
        "numeric": extract.quantify(values),
        "spelling": dsp_pex.scores(values),
        "case": mode,
        "study": audit.PIN,
    }
    (REPORTS / "response.json").write_bytes(formatted(result))
    print("NETWORKS", mode, result["numeric"], digest(formatted(result)), flush=True)
    print("No integrated check, timing refresh, physical measurement or release.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", choices=PANELS)
    perform(PANELS[parser.parse_args().panel])
