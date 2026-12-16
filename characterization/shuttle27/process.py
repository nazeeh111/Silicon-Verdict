"""Run device, rule and extraction controls under the public carrier PDK."""

import argparse
import json
import subprocess
from pathlib import Path

from manufacturing import dsp_pex, four_check, fourway
from manufacturing.devices import drc, run, schematic
from manufacturing.devices.sources import GATES, GDS, PNL, compare_logic
from manufacturing.extraction import macro, probe
from manufacturing.panels import extract
from manufacturing.records import TOP, digest, formatted, require

from . import technology as tech
from .inputs import BASE

STAGE = "process-carrier27"
OUT = BASE / "process"
REPORTS = OUT / "reports"
LAYOUTS = ("four", "exchange4")
KINDS = ("bare", "filler")
DRC_KEYS = (
    "runner",
    "main_deck",
    "protocol",
    "tool",
    "gds",
    "checks",
    "category_instances",
    "category_names_sha256",
    "descriptions",
    "markers",
    "marker_sha256",
    "markers_present",
    "violations",
    "runner_exit",
)
PEX_KEYS = (
    "gds",
    "capacitors",
    "spice_cap_sha256",
    "extraction_sha256",
    "ext_counts",
    "elements",
    "values_sha256",
    "signs",
)
PLAN = "782284866638585cef7800e30ad34b9c6a05c9bdb2843d0bb25c37fb2c307d59"


def fields(row, keys):
    return {k: row[k] for k in keys}


def signature(mode, files, streams):
    tech.check()
    require(mode in LAYOUTS and set(streams) == {*KINDS, "drawing"}, "GDS set")
    return {
        "schema": "sv-carrier27-process-1",
        "plan": PLAN,
        "technology": tech.PIN,
        "source_pdk": tech.REVISIONS[0],
        "checked_pdk": tech.REVISIONS[1],
        "kit": four_check.PINS[mode],
        "design": mode,
        "top": TOP,
        "klayout": run.TOOL,
        "lvs_deck": run.DECK,
        "spice": schematic.SPICE,
        "cdl": schematic.CDL,
        "magic": probe.MAGIC,
        "technology_scripts": probe.PINS,
        "probe": digest((probe.HERE / "probe.tcl").read_bytes()),
        "streams": {k: digest(raw) for k, raw in streams.items()},
        "netlists": {k: digest(files[k]) for k in (PNL, GATES)},
        "physical": False,
        "integrated": False,
        "approved": False,
        "decision": "HOLD",
    }


def inputs(mode):
    require(
        PLAN and digest(Path(__file__).with_name("process.md").read_bytes()) == PLAN,
        "process comparison scope",
    )
    parts = fourway.payload(mode)
    sets, copy = four_check.audit(parts)
    files = sets[mode]
    review = json.loads(parts["diagnostic/density.json"])["copy"]
    streams = macro.controls(review, files[GDS], copy)
    previous = {
        "inventory": json.loads(parts["checks/inventory.json"]),
        "devices": {
            "bare": json.loads(parts["checks/deep.json"])["results"],
            "filler": json.loads(parts["diagnostic/comparisons.json"]),
        },
        "drc": {
            "bare": fields(json.loads(parts["checks/drc.json"]), DRC_KEYS),
            "filler": fields(review["rules"], DRC_KEYS),
        },
        "pex": json.loads(parts["diagnostic/response.json"])["records"],
    }
    prior = previous["inventory"]
    require(
        prior["gds_sha256"] == digest(files[GDS])
        and prior["pnl_sha256"] == digest(files[PNL])
        and prior["revision"] == tech.REVISIONS[0]
        and all(previous["pex"][k]["gds"] == digest(b) for k, b in streams.items()),
        "wrong layout or diagnostic",
    )
    return signature(mode, files, streams), files, streams, previous


def tools(original, carrier, magic):
    tech.checkouts(original, carrier)
    require(
        subprocess.check_output(["klayout", "-b", "-v"], text=True).strip()
        == "KLayout " + run.TOOL,
        "KLayout version",
    )
    require(
        tech.git(magic, "rev-parse", "HEAD").decode().strip() == probe.MAGIC,
        "Magic source",
    )
    root = carrier.resolve()
    deck = root / tech.KIT / "libs.tech/klayout/tech/lvs/sg13cmos5l.lvs"
    require(digest(deck.read_bytes()) == run.DECK, "LVS script")
    folder = root / tech.KIT / "libs.tech/magic"
    for suffix, pin in probe.PINS.items():
        require(
            digest((folder / (tech.KIT + suffix)).read_bytes()) == pin,
            "extraction script",
        )
    spice = (root / tech.LIB / "spice/sg13cmos5l_stdcell.spice").read_bytes()
    cdl = (root / tech.LIB / "cdl/sg13cmos5l_stdcell.cdl").read_bytes()
    require((digest(spice), digest(cdl)) == (schematic.SPICE, schematic.CDL), "library")
    return deck, spice, cdl, folder / (tech.KIT + ".magicrc")


def analyze(report, previous):
    require(set(report["layouts"]) == set(KINDS), "missing geometry")
    comparisons = {}
    for kind, row in report["layouts"].items():
        prior = previous["inventory"].copy()
        prior.update(gds_sha256=report["streams"][kind], revision=tech.REVISIONS[1])
        require(row["inventory"] == prior, "wrong schematic or layout")
        results = row["devices"]
        require(set(results) == set(schematic.FAULTS), "missing control")
        require(
            all(
                type(x["match"]) is bool
                and x["layout_devices_before_simplification"] > 0
                for x in results.values()
            ),
            "empty LVS",
        )
        rules = row["drc"]
        require(
            set(rules) == set(DRC_KEYS)
            and rules["gds"] == report["streams"][kind]
            and rules["checks"] == previous["drc"][kind]["checks"]
            and rules["markers_present"] is (rules["markers"] > 0)
            and rules["runner_exit"] == int(rules["markers_present"])
            and rules["markers"]
            == sum(sum(per_cell.values()) for per_cell in rules["violations"].values()),
            "wrong DRC scope",
        )
        comparisons[kind] = {
            "matches": {f: results[f]["match"] for f in schematic.FAULTS},
            "devices_unchanged": results == previous["devices"][kind],
            "drc_unchanged": rules == previous["drc"][kind],
            "markers": rules["markers"],
        }
    records = report["networks"]
    require(set(records) == set(report["streams"]), "missing extraction control")
    contrasts = {}
    for kind, row in records.items():
        require(
            row["gds"] == report["streams"][kind]
            and row["capacitors"] > 0
            and row["elements"]["C"] == row["capacitors"],
            "wrong extraction",
        )
        first = previous["pex"][kind]
        contrasts[kind] = {
            "different_fields": [k for k in PEX_KEYS if row[k] != first[k]],
            "capacitors": row["capacitors"],
            "identical_spice_text": row["text_sha256"] == first["text_sha256"],
            "same_diagnostics": row["diagnostics_sha256"]
            == first["diagnostics_sha256"],
        }
    return {"layout": comparisons, "network": contrasts}


def perform(mode, original, carrier, magic):
    header, files, streams, previous = inputs(mode)
    deck, spice, cdl, rc = tools(original, carrier, magic)
    REPORTS.mkdir(exist_ok=False, parents=True)
    lib = schematic.schematic_library(spice, cdl)
    prior = previous["inventory"]
    require(
        compare_logic(files[PNL], files[GATES], lib) == prior["instances"], "coverage"
    )
    rows = {}
    for kind in KINDS:
        path = (OUT / kind).resolve()
        gds = streams[kind]
        inventory = schematic.stage(
            files[PNL],
            gds,
            spice,
            cdl,
            path,
            expected_counts=prior["devices_with_multiplicity"],
        )
        # stage labels its scratch inventory with the library source revision.
        # Record the actual checked fork with those byte-identical library files.
        inventory = {**inventory, "revision": tech.REVISIONS[1]}
        devices = {
            variant: run.compare(deck, path, "deep", variant)
            for variant in schematic.FAULTS
        }
        rule_dir = path / "rules"
        rule_dir.mkdir()
        result = drc.run_deck(
            mode,
            carrier.resolve(),
            rule_dir,
            "carrier27",
            gds,
            diagnostic=kind == "filler",
        )
        # Project only observed fields. The tool wrapper's legacy revision and
        # run fields refer to its original use, never to this experiment.
        rules = fields(result, DRC_KEYS)
        rows[kind] = {"inventory": inventory, "devices": devices, "drc": rules}
        print(
            kind,
            "rules",
            rules["violations"],
            "LVS",
            {k: v["match"] for k, v in devices.items()},
            flush=True,
        )
        (REPORTS / (kind + "-checks.json")).write_bytes(formatted(rows[kind]))
    records = {}
    counts = {}
    for name, stream in streams.items():
        _, records[name], counts[name] = dsp_pex.extract(name, stream, rc, REPORTS)
    report = {
        **header,
        "layouts": rows,
        "networks": records,
        "numeric": extract.quantify(counts),
        "spelling": dsp_pex.scores(counts),
    }
    report["comparison"] = analyze(report, previous)
    (REPORTS / "comparison.json").write_bytes(formatted(report))
    print("COMPARISON", json.dumps(report["comparison"], sort_keys=True), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=LAYOUTS)
    cli.add_argument("--original", type=Path, default=Path("build/ihp"))
    cli.add_argument("--carrier", type=Path, default=Path("build/pdk27"))
    cli.add_argument("--magic", type=Path, default=Path("build/tool"))
    cli.add_argument("--inputs-only", action="store_true")
    a = cli.parse_args()
    if a.inputs_only:
        print(inputs(a.mode)[0]["streams"])
    else:
        perform(a.mode, a.original, a.carrier, a.magic)
