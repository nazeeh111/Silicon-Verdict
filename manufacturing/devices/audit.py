"""Independent accounting for device comparisons on exactly identified streams."""

import argparse
import json
from collections import Counter

from manufacturing.records import (
    REPOSITORY,
    REV,
    TOP,
    digest,
    formatted,
    require,
    tree,
    verify,
)

from .labels import ORIGINAL, without_device_text
from .run import DECK, TOOL
from .schematic import CDL, DEFAULT, FAULTS, HERE, PLAN, PORTS, SPICE
from .sources import MODELS, acquire, binding, prepare

LOCK = {
    "drc": (
        "49023336198",
        "fb425075072a6a716098f35c1593a14c5f46ffc5",
        "40a4d3b5da2b01b237d14c396573952a631110a2",
        "5bbab63b3ec51017a95481b978384b56b939f2d344c827c103b7bde4b9ef7a2d",
    ),
    "drc_first": (
        "49021761500",
        "3e811b3b893cab33c2a9a00a8d6b78a31230b147",
        "0d7ebb893271a9fda61151173bd85ebd57049cf0",
        "905f472ee416701a14d010e7fcabd2ee0b0e76e0761695236dd8b7df25a1709d",
    ),
    "sv1": (
        "49018866436",
        "655b702b0a8b883c154dc04196dcc74a294cabea",
        "b463895ebb4fa474fa82d65838e6e4838400aa1f",
        "b0afa049c0703cee6683ad1b64202c5cb08f59e8318bbe937e4acde8444c4d52",
    ),
    "suite": (
        "49019576916",
        "17892237f35627614b2771e76cd5938a99d8a1be",
        "a3949550eee0862f38cf7ee16789310f90d16d20",
        "ecd94116433d9206ae535a496fa316c8fce7511257b300977014cd63369e73cf",
    ),
    "flat": (
        "49020099925",
        "2159890fcc10399575448f88e4e1910e253f4284",
        "b8aeecfb971584ec16551fda27eb69790e029276",
        "4f4b9e141c2043c1ca3509f6f52b0eb744131dce790106e51a27b4978f6d753b",
    ),
}
WIDTH_CELL = "sg13cmos5l_a21oi_1"


def records(name, raw=False, fetch=False):
    run, commit, source, pin = LOCK[name]
    folder = HERE / name
    data = (folder / "manifest.json").read_bytes()
    require(digest(data) == pin, "report manifest changed")
    manifest = json.loads(data)
    flow = "block-drc" if name.startswith("drc") else "devices"
    require(
        manifest["head_sha"] == source
        and manifest["path"] == f".github/workflows/{flow}.yml"
        and manifest["html_url"] == REPOSITORY + "/actions/runs/" + run
        and manifest["conclusion"] == "success",
        "report origin",
    )
    actual = tree(commit, fetch) if raw or fetch else None
    out = {}
    for path, h in manifest["files"].items():
        require(path.startswith("audit/"), "unexpected report path")
        key = path.removeprefix("audit/")
        v = (folder / key).read_bytes()
        require(digest(v) == h, "changed comparison " + key)
        if actual is not None:
            require(
                actual["manifest.json"] == data and actual[path] == v,
                "different git evidence",
            )
        out[key] = json.loads(v)
    return out


def identity(inv, report, mode):
    require(
        inv["physical"]
        is inv["authorization"]
        is report["authorized"]
        is report["physical"]
        is False
        and inv["revision"] == report["pdk"] == REV
        and inv["plan"] == PLAN
        and inv["cdl_sha256"] == CDL
        and inv["library_sha256"] == SPICE
        and report["mode"] == mode
        and report["tool"] == TOOL
        and report["deck"] == DECK
        and inv["ports"] == PORTS
        and report["inventory_sha256"] == digest(formatted(inv)),
        "bad process, domain, ports or source",
    )
    require(
        set(inv["variants"]) == set(FAULTS)
        and len({v["sha256"] for v in inv["variants"].values()}) == 3
        and inv["variants"]["reference"]["fault"] is None
        and inv["variants"]["width"]["fault"] == WIDTH_CELL + "/MN0 w=740nm to 370nm"
        and inv["variants"]["flipflop"]["fault"].endswith(" to VGND"),
        "invalid controls",
    )
    for result in report["results"].values():
        require(
            result["layout_devices_before_simplification"] > 0
            and result["schematic_devices_per_definition"]
            == sum(inv["devices_per_definition"].values())
            > 0,
            "empty or partial extraction",
        )
        total = result["database"]["pairs"]
        by_cell = result["database"]["circuits"]
        require(
            Counter(d["status"] for d in by_cell.values()) == total["circuit"],
            "circuit count",
        )
        for name in ("pin", "net", "device", "subcircuit"):
            count = Counter()
            for cell in by_cell.values():
                values = cell["pairs"][name]
                require(
                    all(type(n) is int and n > 0 for n in values.values()),
                    "invalid pair count",
                )
                count.update(values)
            require(dict(count) == total[name], "inconsistent " + name + " totals")


def validate(label, inv, report):
    if label == "accumulator_area":
        source = json.loads(
            (HERE.parents[1] / "asic/accumulator/area/design.json").read_bytes()
        )
        require(
            source["electrically_eligible"] is True
            and source["physical"] is source["approved_for_submission"] is False
            and source["process"]["PDK_VERSION"] == REV,
            "incorrect one-tile scope",
        )
    else:
        source = binding(label)[1]
    return validate_comparison(source, inv, report)


def validate_comparison(source, inv, report):
    """Apply the same positive and fault-localization tests to a bound source."""
    identity(inv, report, "deep")
    require(
        inv["gds_sha256"] == source["gds_sha256"] and "diagnostic_only" not in inv,
        "different stream",
    )
    require(
        sum(inv["by_type"].values()) == inv["instances"]
        and all(
            isinstance(k, str) and type(n) is int and n > 0
            for k, n in inv["by_type"].items()
        ),
        "wrong multiplicity",
    )
    active = {
        k: v for k, v in inv["by_type"].items() if not k.startswith("sg13cmos5l_fill_")
    }
    control = report["results"]
    require(set(control) == set(FAULTS), "missing fault control")
    for kind, result in control.items():
        db = result["database"]
        counts = db["pairs"]
        cells = db["circuits"]
        require(
            set(cells) == set(active) | {TOP}
            and cells[TOP]["pairs"]["pin"] == {"Match": 45},
            "port count or cell scope",
        )
        failed = {k for k, v in cells.items() if v["status"] != "Match"}
        desired = {"reference": set(), "flipflop": {TOP}, "width": {WIDTH_CELL}}
        require(
            result["match"] is (kind == "reference") and failed == desired[kind],
            "wrong decision or fault location",
        )
        if kind == "reference":
            require(
                all(set(t) == {"Match"} for t in counts.values()),
                "nonmatching positive comparison",
            )
            require(
                counts["subcircuit"] == {"Match": sum(active.values())}
                and counts["device"]
                == {"Match": sum(inv["devices_per_definition"].values())},
                "missing non-filler instance or device",
            )
            placed = 0
            for cell, n in active.items():
                p = cells[cell]["pairs"]["device"]
                require(
                    set(p) == {"Match"} and p["Match"] > 0, "unextracted cell " + cell
                )
                placed += n * p["Match"]
            require(
                placed == sum(inv["devices_with_multiplicity"].values()),
                "device count weighted by placement",
            )
        elif kind == "width":
            require(
                cells[WIDTH_CELL]["pairs"]["device"].get("MatchWithWarning") == 1
                and cells[WIDTH_CELL]["status"] == "NoMatch",
                "missed MOS change",
            )
        elif kind == "flipflop":
            require(
                cells[TOP]["pairs"]["subcircuit"].get("Mismatch") == 1
                and cells[TOP]["status"] == "NoMatch",
                "missed connectivity change",
            )
    return {
        "instances": sum(active.values()),
        "placed": placed,
        "device_definitions": sum(inv["devices_per_definition"].values()),
        "has_electrical_exception": bool(source.get("electrical_exceptions")),
        "gds_sha256": inv["gds_sha256"],
    }


def flat(product):
    raw = product["sv1/flat.json"]
    inv = product["sv1/inventory.json"]
    desc = product["sv1/labels.json"]
    altered = product["top_labels/inventory.json"]
    with_labels = product["top_labels/flat.json"]
    identity(inv, raw, "flat")
    identity(altered, with_labels, "flat")
    require(
        digest(formatted(raw)) == ORIGINAL
        and raw["results"]["reference"]["match"] is False
        and desc["original_match"] is desc["approved"] is False,
        "original flat failure must remain visible",
    )
    _, files = verify()[0]
    changed, proof = without_device_text(files["submission/" + TOP + ".gds"])
    require(
        all(desc[k] == v for k, v in proof.items())
        and proof["original"] == inv["gds_sha256"]
        and altered
        == dict(
            inv,
            diagnostic_only=True,
            archived_gds_sha256=proof["original"],
            gds_sha256=digest(changed),
        )
        and proof["original"] != digest(changed),
        "not a label-only derivative",
    )
    require(
        (
            desc["original_view"]["first"]["pins"],
            desc["original_view"]["first"]["macro_names"],
        )
        == (3818, 0)
        and desc["original_view"]["second"]["pins"]
        == desc["original_view"]["second"]["macro_names"]
        == 45
        and raw["results"]["reference"]["database"]["pairs"]["net"].get(
            "MatchWithWarning"
        )
        == 16
        and all(
            desc["diagnostic_view"][side]["pins"]
            == desc["diagnostic_view"][side]["macro_names"]
            == 45
            for side in ("first", "second")
        ),
        "incorrect port diagnosis",
    )
    positive = with_labels["results"]["reference"]
    require(
        set(with_labels["results"]) == set(FAULTS)
        and positive["database"]["pairs"]["device"] == {"Match": 32788}
        and positive["database"]["pairs"]["net"] == {"Match": 17305}
        and positive["database"]["pairs"]["pin"] == {"Match": 45}
        and positive["match"] is desc["diagnostic_match"] is True
        and all(
            with_labels["results"][change]["match"] is False for change in FAULTS[1:]
        ),
        "incorrect flat control",
    )


def audit(raw=False, fetch=False, rebuild=False, library=DEFAULT):
    require(
        digest((HERE / "protocol.md").read_bytes()) == PLAN, "changed device protocol"
    )
    if fetch and rebuild:
        acquire()
    original = records("sv1", raw, fetch)
    suite = records("suite", raw, fetch)
    diagnostic = records("flat", raw, fetch)
    require(
        set(suite) == {f"{k}/{f}.json" for k in MODELS for f in ("inventory", "deep")},
        "missing model",
    )
    require(
        all(suite["sv1/" + k] == v for k, v in original.items())
        and original["inventory.json"] == diagnostic["sv1/inventory.json"],
        "SV1 inconsistency",
    )
    require(
        set(diagnostic)
        == {
            "sv1/inventory.json",
            "sv1/flat.json",
            "sv1/labels.json",
            "top_labels/inventory.json",
            "top_labels/flat.json",
        },
        "missing control data",
    )
    results = {}
    for label in MODELS:
        inv = suite[label + "/inventory.json"]
        summary = suite[label + "/deep.json"]
        results[label] = validate(label, inv, summary)
        if rebuild:
            require(prepare(label, library, fetch) == inv, "local schematic differs")
    flat(diagnostic)
    require(
        len({v["gds_sha256"] for v in results.values()}) == len(MODELS),
        "duplicate layout",
    )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--raw",
        action="store_true",
        help="also verify the comparison evidence branches",
    )
    parser.add_argument(
        "--fetch", action="store_true", help="obtain the public git objects first"
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="also rebuild with the pinned CDL and SPICE",
    )
    options = parser.parse_args()
    results = audit(**vars(options))
    for key, r in results.items():
        print(
            key,
            r["instances"],
            "non-filler placements,",
            r["placed"],
            "device calls",
            "electrical exception" if r["has_electrical_exception"] else "",
        )
    print(
        "PASS",
        len(results),
        "hierarchical checks,",
        2 * len(results),
        "detected faults,",
        sum(r["placed"] for r in results.values()),
        "device calls across designs",
    )
    print("Original flat port check FAILED. Label-only diagnostic passed. HOLD.")
