"""Rebuild a conditional six-block drawing and test every registered neighbor."""

import argparse
import json
from itertools import product

from asic.carryjoint.trials import put
from manufacturing.density import combine, stream
from manufacturing.devices.sources import GDS
from manufacturing.panels.full_setback.selection import edge
from manufacturing.panels.tile_edge import audit, clearance, geometry
from manufacturing.records import digest, formatted, require, tree

from ..density78 import carrier
from . import delivery, loads, process_check, stage

TARGET = stage.HERE / "records/neighbors.json"


EXPECTED = "d2799150a4d7fb442b44bf09e9e7120b09c8486864fa57a169c648de93a9d09f"


def bound(fill, wires):
    """Certify axis separation without rim filtering, mirrors or pair search.

    Reflection just permutes the four edge distances. For rectangles in
    disjoint tile interiors some axis separates the outlines. On that axis
    an interior island contributes its own margin in addition to a nonnegative
    wire inset and any distance between the two tiles.
    """

    def lower(shapes, margin):
        require(len(shapes) > 0, "empty layer")
        result = min(geometry.W, geometry.H)
        for x, y, u, v in shapes:
            require(
                0 <= x < u <= geometry.W and 0 <= y < v <= geometry.H, "outside tile"
            )
            result = min(result, x, y, geometry.W - u, geometry.H - v)
        require(result >= margin, "insufficient margin")
        return result

    inner = lower(fill, 420)
    lower(wires, 0)
    return inner


def stream_set(mode, fetch):
    if mode in stage.MODES:
        rec, doc, sel = process_check.read(mode)
        data = tree(delivery.PINS[mode]["evidence"], fetch)
        raw = data[GDS]
        files = carrier.restore(sel, raw)
        boxes = sel["levels"]["M2"]
        pin = rec["pin"]
    else:
        key = "manual-" + mode
        doc, pin = audit.archived(key)
        audit.crosscheck(key, doc, None)
        levels, files = geometry.original(mode, fetch)[-2:]
        raw = files["bare"]
        boxes = levels["M2"]
    require(
        mode in geometry.CASES
        and doc["streams"] == {k: digest(v) for k, v in files.items()},
        "geometry choice",
    )
    require(
        doc["physical"] is doc["integrated"] is doc["approved"] is False
        and doc["decision"] == "HOLD",
        "scope",
    )
    for kind in ("bare", "filler"):
        row = doc["layouts"][kind]
        require(
            row["inventory"]["gds_sha256"] == row["drc"]["gds"] == doc["streams"][kind]
            and {k: v["match"] for k, v in row["devices"].items()}
            == {"reference": True, "width": False, "flipflop": False},
            "wrong device controls",
        )
    shapes = sorted(map(tuple, boxes))
    wires = sorted(stream.boxes(raw))
    combine.verify(shapes, wires, geometry.W, geometry.H)
    boundary = edge(shapes)
    require(boundary == bound(shapes, wires), "edge estimate")
    rows = doc["layouts"]["filler"]["drc"]
    note = {
        "pin": pin,
        "baseline": "new pair" if mode in stage.MODES else "earlier four",
        "islands": len(shapes),
        "minimum_setback_nm": boundary,
        "filled_nm2": combine.measure(shapes),
        "fill_coordinates": digest(formatted(shapes)),
        "wires": len(wires),
        "wire_coordinates": digest(formatted(wires)),
        "streams": doc["streams"],
        "markers": rows["markers"],
        "layout_checks": digest(formatted(doc["layouts"])),
    }
    print(
        mode,
        note["markers"],
        note["minimum_setback_nm"],
        len(shapes),
        note["streams"]["filler"],
        flush=True,
    )
    return note, clearance.rim(raw, shapes)


def verify(report):
    loads.protocol()
    blocks = report["blocks"]
    names = set(geometry.CASES)
    require(
        set(blocks) == names
        and len(names) == 6
        and len({n["streams"]["filler"] for n in blocks.values()}) == 6,
        "incomplete panel",
    )
    require(
        report["schema"] == "sv-six-setbacks-1"
        and report["plan"] == loads.PLAN
        and report["physical"] is report["approved"] is report["integrated"] is False
        and report["decision"] == "HOLD"
        and report["approval_required"] is True,
        "claims",
    )
    for m, r in blocks.items():
        if m in stage.MODES:
            rec, doc, sel = process_check.read(m)
            expected = sel["copy"]["layers"]["M2"]
            require(
                r["islands"] == expected["count"]
                and r["fill_coordinates"] == expected["rectangles_sha256"],
                "wrong fill",
            )
            pin = rec["pin"]
        else:
            doc, pin = audit.archived("manual-" + m)
        require(
            r["pin"] == pin
            and r["streams"] == doc["streams"]
            and r["minimum_setback_nm"] >= 420
            and r["layout_checks"] == digest(formatted(doc["layouts"]))
            and r["markers"] == doc["layouts"]["filler"]["drc"]["markers"] == 0,
            "unqualified case",
        )
    marks = report["neighbors"]
    require(
        marks["orientations"] == 1152
        and marks["failed_by_pair"]
        == {a + "/" + b: 0 for a, b in product(names, repeat=2)}
        and marks["failures"]
        == marks["violating_gaps"]
        == marks["largest_move_nm"]
        == 0
        and not marks["witnesses"],
        "interference",
    )
    require(
        report["outlines"] == json.loads(formatted(clearance.outlines()))
        and report["outlines"]["assigned"] is False,
        "hypothetical outlines",
    )
    require(digest(formatted(report)) == EXPECTED, "changed neighbor record")


def compute(fetch):
    loads.protocol()
    views, records = {}, {}
    for mode in geometry.CASES:
        records[mode], views[mode] = stream_set(mode, fetch)
    doc = {
        "schema": "sv-six-setbacks-1",
        "plan": loads.PLAN,
        "approval_required": True,
        "blocks": records,
        "outlines": clearance.outlines(),
        "neighbors": clearance.enumerate_cases(views),
        "physical": False,
        "integrated": False,
        "approved": False,
        "decision": "HOLD",
    }
    return json.loads(formatted(doc))


def run(record=False, raw=False, fetch=False):
    if record or raw or fetch:
        doc = compute(fetch)
        print(
            "Enumeration",
            doc["neighbors"]["orientations"],
            "conflicts",
            doc["neighbors"]["failures"],
            flush=True,
        )
        put(TARGET, formatted(doc), record)
    actual = json.loads(TARGET.read_bytes())
    verify(actual)
    print(
        "Checked six metal proposals on the unassigned carrier map.",
        digest(formatted(actual)),
        "HOLD",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    run(**vars(parser.parse_args()))
