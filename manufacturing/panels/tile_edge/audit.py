"""Verify DRC, transistor correspondence and every archived Magic extraction.

The default path reads compact reports only. --raw opens the two geometry
trees, the carrier reports and all three SPICE exports for each proposal.
"""

import argparse
import gzip
import json
from collections import Counter

from asic.carryjoint.trials import put
from asic.recurrence import archives
from characterization.shuttle27 import process, technology
from manufacturing import dsp_pex
from manufacturing.devices import schematic
from manufacturing.panels import extract
from manufacturing.records import digest, formatted, require

from . import clearance, transfer
from . import geometry as geo

PINS = {
    "manual-carrytile": "9a5c65efcba526f176cecebf3a0ab5b588e395e0e1f393335815c3124c648b08",
    "manual-carryfliptile": "00cf9f1caea71606709198d73c38a8ea6ae3d0f52213ae7bfff03f1c6598e33f",
    "manual-carryrace": "724681f2a2d31cdda96a0d8e50c5f823a31401d57e78b86e065c0f5273e35558",
    "manual-carryfliprace": "d37a5625870a18c47b8c9bb814b5e573e0050e1f5bc81775376769aadfe96478",
    "manual-carrybase": "3ebadf568aca7a8472cd22ca1db62187ad054ce67be341f8fac0b36f173d4884",
    "manual-carryflipbase": "460332727cfd748d797b1a4d086260d9ba41ac072b8d25fe78baf06408f15e1d",
    "edge-carryflipbase": "f1633c40d176b3fadf0650d0b923aa0cf360b5c2cca9399cf45bbecf3295f959",
}
PRIMARY = "556abcd950c9475e32354914a797b840bad18271"
RECOVERY = "7778163f6a692bbc8a94937532a9fa713bbfbc7f"
SELECTION = "7df19e3cc5127f407e82da6444cfd0e4d1d0964a7e30ddc5282e55242104e60f"
SWEEPS = "01de861d91b237b565671e789715bb80cce2a92b9cef8f5c72f6080b3a9a53bf"
BOUNDARY = "29e618d04858c8b808b952a287735a446c6ac886db8977e961347cbcb711dc8e"
OUT = geo.RESULTS / "report.json"


def checked(path, pin):
    raw = (geo.RESULTS / path).read_bytes()
    require(digest(raw) == pin, "different signed input " + path)
    return json.loads(raw)


def separation():
    geo.conditions()
    header = checked("selection.json", SELECTION)
    checked("sweeps.json", SWEEPS)
    report = checked("clearance.json", BOUNDARY)
    require(
        header["solver"] == geo.search.CODE
        and header["sweep_sha256"] == SWEEPS
        and header["target_nm2"] == geo.search.TARGET
        and report["plan"] == header["plan"] == geo.PLAN
        and report["selected_gds"] == header["streams"]["filler"]
        and report["outlines"] == json.loads(formatted(clearance.outlines())),
        "geometry or placement drift",
    )
    table = header["trials"]
    for pos, case in enumerate(table):
        require(
            case["edge_nm"] == 210 + 5 * pos
            and case["combined_nm2"] >= case["clipped_nm2"]
            and case["meets"] is (case["combined_nm2"] >= geo.search.TARGET),
            "unaccounted margin",
        )
    edge = max(t["edge_nm"] for t in table if t["meets"])
    require(
        len(table) == 43
        and edge == header["selected_nm"] == report["selected_setback_nm"],
        "another candidate chosen",
    )
    for k in ("prior", "selected"):
        obs = report[k]
        require(
            obs["orientations"] == 1152
            and len(obs["failed_by_pair"]) == 36
            and obs["failures"]
            == len(obs["witnesses"])
            == sum(obs["failed_by_pair"].values()),
            "incomplete pair enumeration",
        )
    return header, report


def archived(key, raw=False, fetch=False):
    require(key in transfer.ALL and key in PINS, "proposal key")
    root = geo.RESULTS / key
    body = (root / "receipt.json").read_bytes()
    require(digest(body) == PINS[key], "run identity")
    rec = json.loads(body)
    manifest = archives.check(rec, transfer.JOB)
    expected = {
        "comparison.json",
        "bare-checks.json",
        "filler-checks.json",
        "bare.json",
        "filler.json",
        "drawing.json",
    }
    if key == transfer.ALTERNATE:
        expected |= {"selection.json", "sweeps.json"}
    prefix = transfer.PREFIX
    require(
        set(manifest["files"]) == {prefix + k for k in expected}
        and digest(formatted(manifest)) == rec["pin"]["manifest_sha256"]
        and manifest["head_sha"]
        == (RECOVERY if key == "manual-carryfliprace" else PRIMARY),
        "workflow inputs",
    )
    report = gzip.decompress((root / "comparison.json.gz").read_bytes())
    require(
        digest(report) == manifest["files"][prefix + "comparison.json"],
        "changed report",
    )
    doc = json.loads(report)
    for k in process.KINDS:
        require(
            digest(formatted(doc["layouts"][k]))
            == manifest["files"][prefix + k + "-checks.json"],
            "different physical-check report",
        )
    if key == transfer.ALTERNATE:
        require(
            manifest["files"][prefix + "sweeps.json"] == SWEEPS
            and manifest["files"][prefix + "selection.json"] == SELECTION,
            "altered search",
        )
    if raw or fetch:
        files = archives.raw(rec, transfer.JOB, fetch)
        h, _, _, prior = transfer.setup(key, fetch)
        require(
            {
                k: v
                for k, v in doc.items()
                if k not in {"layouts", "networks", "numeric", "spelling", "comparison"}
            }
            == h,
            "header or streams",
        )
        require(process.analyze(doc, prior) == doc["comparison"], "carrier contrasts")
        caps = {
            k: extract.read_text(files[prefix + k + ".json"], item)
            for k, item in doc["networks"].items()
        }
        require(
            dsp_pex.scores(caps) == doc["spelling"]
            and extract.quantify(caps) == doc["numeric"],
            "changed capacitor counts",
        )
    return doc, rec["pin"]


def crosscheck(key, doc, selection):
    original = "manual-" + key.split("-", 1)[1]
    old = extract.verify(original)
    expected = {k: v["gds"] for k, v in old["records"].items()}
    changed = key == transfer.ALTERNATE
    if changed:
        require(
            selection["source"] == expected["filler"]
            and selection["streams"]["bare"] == expected["bare"],
            "wrong parent placement",
        )
        expected = selection["streams"]
    require(
        doc["schema"] == "sv-tile-carrier-check-1"
        and doc["design"] == key
        and doc["physical"] is doc["approved"] is doc["integrated"] is False
        and doc["decision"] == "HOLD"
        and doc["plan"] == geo.PLAN
        and doc["streams"] == expected
        and doc["prior_extraction"] == extract.PINS[original]
        and doc["technology"] == technology.PIN
        and (doc["source_pdk"], doc["checked_pdk"]) == technology.REVISIONS
        and doc["selection"] == (SELECTION if changed else None),
        "unexpected technology or geometry",
    )
    require(
        set(doc["layouts"]) == set(process.KINDS)
        and set(doc["networks"]) == set(expected),
        "missing group",
    )
    population = None
    results = {}
    for k, item in doc["layouts"].items():
        circuit = item["inventory"]
        rules = item["drc"]
        require(
            circuit["gds_sha256"] == rules["gds"] == expected[k]
            and circuit["revision"] == technology.REVISIONS[1]
            and circuit["physical"] is circuit["authorization"] is False,
            "swapped inventory",
        )
        terms = circuit["devices_with_multiplicity"]
        if population is None:
            population = terms
        require(terms == population, "different device inventory")
        require(
            set(rules) == set(process.DRC_KEYS)
            and rules["checks"] == ["main", "antenna", "density", "sg13cmos5l_maximal"]
            and rules["markers"]
            == sum(sum(x.values()) for x in rules["violations"].values())
            and rules["markers_present"] is (rules["markers"] > 0)
            and rules["runner_exit"] == int(rules["markers_present"])
            and rules["markers"] == doc["comparison"]["layout"][k]["markers"],
            "missing or inconsistent rule results",
        )
        tests = item["devices"]
        passes = {mask: v["match"] for mask, v in tests.items()}
        require(
            set(tests) == set(schematic.FAULTS)
            and all(type(ok) is bool for ok in passes.values())
            and passes == doc["comparison"]["layout"][k]["matches"]
            and all(
                t["layout_devices_before_simplification"] > 0 for t in tests.values()
            ),
            "missing or unbound device controls",
        )
        results[k] = {
            "gds": rules["gds"],
            "markers": rules["markers"],
            "categories": rules["category_instances"],
            "violations": rules["violations"],
            "devices": passes,
            "expected_match_and_faults": passes
            == {"reference": True, "width": False, "flipflop": False},
        }
    exported = {}
    for k, record in doc["networks"].items():
        baseline = old["records"][k]
        same = record["text_sha256"] == baseline["text_sha256"]
        delta = [x for x in process.PEX_KEYS if record[x] != baseline[x]]
        n = record["capacitors"]
        require(
            record["gds"] == expected[k]
            and n == record["elements"]["C"] == sum(record["signs"].values())
            and n > 0
            and doc["comparison"]["network"][k]["identical_spice_text"] is same
            and delta == doc["comparison"]["network"][k]["different_fields"],
            "inconsistent export result",
        )
        exported[k] = {
            "capacitors": n,
            "same_spice_text": same,
            "differences": delta,
            "same_layout": expected[k] == baseline["gds"],
        }
    return {"population": population, "blocks": results, "extraction": exported}


def run(*, raw=False, fetch=False, record=False):
    selection, report = separation()
    rows = {}
    counts = Counter()
    for key in transfer.ALL:
        doc, pin = archived(key, raw, fetch)
        entry = crosscheck(key, doc, selection)
        for name, v in entry["blocks"].items():
            counts[name + "_markers"] += v["markers"]
            counts["controls_as_expected"] += v["expected_match_and_faults"]
        for v in entry["extraction"].values():
            counts["same_geometry"] += v["same_layout"]
            counts["same_geometry_same_spice"] += (
                v["same_layout"] and v["same_spice_text"]
            )
        rows[key] = {"archive": pin, **entry}
        print(
            key,
            [v["markers"] for v in entry["blocks"].values()],
            [v["same_spice_text"] for v in entry["extraction"].values()],
            flush=True,
        )
    require(len({v["archive"]["commit"] for v in rows.values()}) == 7, "missing report")
    if raw or fetch:
        rebuilt = clearance.study(fetch=fetch)
        require(formatted(rebuilt) == formatted(report), "changed perimeter check")
    evidence = {
        "schema": "sv-tile-edge-check-1",
        "plan": geo.PLAN,
        "physical": False,
        "approved": False,
        "integrated": False,
        "decision": "HOLD",
        "totals": dict(counts),
        "selection": SELECTION,
        "clearance": BOUNDARY,
        "reports": rows,
    }
    put(OUT, formatted(evidence), record)
    print(evidence["totals"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    run(**vars(parser.parse_args()))
