"""Reopen the translated streams and check isolated geometry, DRC, LVS and PEX."""

import argparse
import json
import re
from pathlib import Path

from asic.accumulator.study import unpack
from characterization.shuttle27 import process, technology
from manufacturing import dsp_pex
from manufacturing.density import place
from manufacturing.devices import drc, run, schematic
from manufacturing.devices.sources import PNL
from manufacturing.extraction import probe
from manufacturing.panels import bounds
from manufacturing.records import TOP, digest, formatted, require

from . import geometry as g

STAGE = "process-shift"
PREFIX = "audit/carrier27/shift/reports/"
ROOT = process.OUT.parent / "shift"
REPORTS = ROOT / "reports"
INPUT = "32102020f61d029e5d2dad4330acaa63f958aa34fad34c3be9d2c73a15fc37b1"


def inspect(file, mode, tag, case):
    """Verify KLayout's actual polygons against the unmoved source rectangles."""
    from klayout import db

    require(digest(file.read_bytes()) == case["gds"], "layout digest")
    layout = db.Layout()
    layout.read(str(file))
    top = layout.top_cell()
    require(
        layout.dbu == 0.001
        and top.name == TOP
        and top.bbox() == db.Box(0, 0, g.WIDTH, g.HEIGHT),
        "extent",
    )
    seed = unpack(json.loads((bounds.BASE / mode / "rectangles.json").read_bytes()))
    areas = {}
    for name, layer in place.LEVELS.items():
        records = case["layers"][name]
        dx = g.SHIFT[tag] if name == "M2" else 0
        want = sorted((x + dx, y, u + dx, v) for x, y, u, v in seed[name])
        seen = []
        for shape in top.shapes(layout.layer(layer, 22)).each():
            loc = shape.bbox()
            require(
                shape.is_box()
                or (shape.is_polygon() and shape.polygon.area() == loc.area()),
                "unexpected polygon",
            )
            seen.append((loc.left, loc.bottom, loc.right, loc.top))
        require(
            sorted(seen) == want and records["count"] == len(seen),
            "shifted position " + name,
        )

        def region(code, lid=layer):
            return db.Region(top.begin_shapes_rec(layout.layer(lid, code))).merged()

        wiring, fill, slits = region(0), region(22), region(24)
        effective = ((wiring + fill) - slits).merged().area()
        require(
            fill.area() == records["fill_nm2"]
            and effective == records["drawn_nm2"] + records["fill_nm2"],
            "changed area " + name,
        )
        areas[name] = {
            "wire": wiring.area(),
            "slits": slits.area(),
            "fill": fill.area(),
            "counted": effective,
            "coordinates": digest(formatted(sorted(seen))),
        }
    return areas


def input_guard(mode):
    require(digest(g.RECORD.read_bytes()) == INPUT, "unregistered geometry")
    streams, summary = g.check(mode)
    require(
        summary["decision"] == "HOLD"
        and not summary["physical"]
        and not summary["approved"],
        "scope",
    )
    return streams, summary


def check_files(folder, mode):
    _, summary = input_guard(mode)
    for tag in g.SHIFT:
        areas = inspect(
            folder / (mode + "-" + tag + ".gds"), mode, tag, summary["variants"][tag]
        )
        print("Checked", mode, tag, areas["M2"], flush=True)


def assess(checks):
    matches = {k: s["match"] for k, s in checks["devices"].items()}
    rules = checks["rules"]
    require(
        set(matches) == set(schematic.FAULTS)
        and all(type(v) is bool for v in matches.values()),
        "missing controls",
    )
    require(
        set(rules) == set(process.DRC_KEYS)
        and rules["checks"] == ["main", "antenna", "density", "sg13cmos5l_maximal"]
        and rules["runner"] == drc.RUNNER
        and rules["tool"] == run.TOOL
        and rules["main_deck"] == drc.MAIN
        and rules["markers"]
        == sum(sum(t.values()) for t in rules["violations"].values())
        and rules["markers_present"] is (rules["markers"] > 0)
        and rules["runner_exit"] == int(rules["markers"] > 0),
        "inconsistent rule verdict",
    )
    controls = matches == {"reference": True, "flipflop": False, "width": False}
    return {
        "markers": rules["markers"],
        "matches": matches,
        "control_pass": controls,
        "isolated_pass": controls and not rules["markers"],
    }


def run_decks(mode):
    carrier = Path("build/pdk27").resolve()
    deck, spice, cdl, rc = process.tools(Path("build/ihp"), carrier, Path("build/tool"))
    streams, inputs = input_guard(mode)
    sources, _, _ = g.bare(mode)
    REPORTS.mkdir(exist_ok=False, parents=True)
    proofs = {}
    for tag, gds in streams.items():
        work = (ROOT / "work" / tag).resolve()
        inventory = schematic.stage(
            sources[PNL], gds, spice, cdl, work, expected_counts=inputs["devices"]
        )
        inventory["revision"] = technology.REVISIONS[1]
        devices = {
            fault: run.compare(deck, work, "deep", fault) for fault in schematic.FAULTS
        }
        rules = work / "rules"
        rules.mkdir()
        dr = drc.run_deck(
            mode + "-" + tag, carrier, rules, "carrier27", gds, diagnostic=True
        )
        proof = {
            "inventory": inventory,
            "devices": devices,
            "rules": process.fields(dr, process.DRC_KEYS),
            "layers": inspect(
                rules / "diagnostic.gds", mode, tag, inputs["variants"][tag]
            ),
        }
        status = assess(proof)
        print("ISOLATED", mode, tag, status, flush=True)
        _, row, _ = dsp_pex.extract(tag, gds, rc, REPORTS)
        # Retain messages about the extraction, never the whole build log.
        warnings = [
            line
            for line in (dsp_pex.TARGET / tag / "run.log").read_text().splitlines()
            if re.search("error|warning", line, re.IGNORECASE)
        ]
        require(
            row["diagnostics_sha256"] == digest(formatted(warnings))
            and row["gds"] == digest(gds),
            "changed extraction",
        )
        proof.update(status=status, network=row, warnings=warnings)
        (REPORTS / (tag + "-checks.json")).write_bytes(formatted(proof))
        proofs[tag] = status
    header = {
        "mode": mode,
        "inputs": inputs,
        "layout_file": INPUT,
        "pdk": list(technology.REVISIONS),
        "tool": probe.MAGIC,
        "tech": probe.PINS,
        "script": digest((probe.HERE / "probe.tcl").read_bytes()),
        "deck": run.DECK,
        "cases": proofs,
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "timing_run": False,
        "integrated": False,
    }
    (REPORTS / "report.json").write_bytes(formatted(header))
    print(mode, proofs, "HOLD. No timing update or submission.", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=g.LAYOUTS)
    p.add_argument("--check", type=Path)
    args = p.parse_args()
    if args.check:
        check_files(args.check, args.mode)
    else:
        run_decks(args.mode)
