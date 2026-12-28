"""Reconcile the issued E macros with their isolated 27a checks. Always HOLD."""

import argparse
import lzma
import sys
import zlib
from collections import Counter

from manufacturing.records import TOP, digest, formatted, require

# Keep all four rows even if the registry cannot be loaded.
MODES = tuple(
    f"{base}-{variant}"
    for base in ("carrytile", "carryfliptile")
    for variant in ("tagged", "matched")
)
RULES = {"M2.j": 35, "M3.j": 35, "M4.j": 35, "TM1.c": 25}
MISSING = {
    "power": "Review PDN-1051 and verify supply connectivity, voltage drop and current limits on the integrated power network.",
    "boundary_and_fill": "Freeze an accepted carrier, neighbors, boundary and final fill. Record the integrated GDS hash.",
    "integrated_drc": "Run the accepted rule, antenna and density decks on that integrated stream. Retain every marker and its disposition.",
    "integrated_lvs": "Compare that stream with the final powered schematic including rail connections. Retain the device comparison and fault controls.",
    "final_timing": "Extract fresh parasitics for that stream and repeat setup and hold checks at all required corners.",
    "authority": "Obtain explicit submission approval tied to the reviewed hashes.",
}
INPUT_ERRORS = (
    OSError,
    ValueError,
    LookupError,
    TypeError,
    AttributeError,
    ImportError,
    lzma.LZMAError,
    zlib.error,
)


def density(selection, layouts):
    """Recompute signed area margins independently of the reported DRC counts."""
    original = selection["original"]
    area = original["width_nm"] * original["height_nm"]
    margins = {"bare": {}, "filler": {}}
    bare = layouts["bare"]["drc"]
    for rule, percent in RULES.items():
        layer = rule.split(".")[0]
        require(
            bare["descriptions"][rule].endswith(f"density [%]: {percent}.00."),
            "unexpected density threshold for " + layer,
        )
        minimum = (area * percent + 99) // 100
        margins["bare"][rule] = original["metals_nm2"][layer] - minimum
        margins["filler"][rule] = (
            selection["copy"]["layers"][layer]["total_nm2"] - minimum
        )
    for key, row in margins.items():
        drc = layouts[key]["drc"]
        expected = {rule: {TOP: 1} for rule, delta in row.items() if delta < 0}
        require(
            drc["violations"] == expected
            and drc["markers"] == len(expected) == (4 if key == "bare" else 0)
            and drc["gds"] == selection["streams"][key],
            key + " density areas and isolated deck disagree",
        )
    return margins


def devices(layout):
    """Cross-check the log verdicts against the circuit comparison database."""
    from manufacturing.devices import schematic

    inventory = layout["inventory"]
    require(inventory["ports"] == schematic.PORTS, "powered schematic ports")
    checks = layout["devices"]
    require(set(checks) == set(schematic.FAULTS), "device controls")
    for name, result in checks.items():
        db = result["database"]
        expected = name == "reference"
        counts = Counter(r["status"] for r in db["circuits"].values())
        require(
            result["match"] is expected
            and dict(counts) == db["pairs"]["circuit"]
            and counts["NoMatch"] == int(not expected)
            and set(counts) <= {"Match", "NoMatch"},
            "conflicting device comparison for " + name,
        )
        if expected:
            require(
                db["circuits"][TOP]["pairs"]["pin"] == {"Match": len(schematic.PORTS)}
                and all(set(row) == {"Match"} for row in db["pairs"].values()),
                "incomplete reference LVS",
            )
    return {key: row["match"] for key, row in checks.items()}


def inspect(mode):
    from characterization.shuttle27 import technology
    from manufacturing.devices.sources import PNL

    from .. import directional, process_check, project

    built = directional.package(mode)[0]
    receipt, doc, selection = process_check.read(mode)
    # The manifest hash covers the reports, not extra claims in its envelope.
    envelope = project.HERE / "records" / "process" / mode / "receipt.json"
    require(
        set(receipt) == {"approved", "physical", "manifest", "pin"}
        and envelope.read_bytes() == formatted(receipt),
        "unsupported process receipt",
    )
    require(
        digest(formatted(built)) == doc["delivery"]
        and built["gds_sha256"] == doc["streams"]["bare"]
        and built["commit"] == built["pin"]["revision"]
        and built["relation"]["net"] == built["net_sha256"]
        and built["relation"]["mode"] == mode,
        "different delivery or original stream",
    )
    require(
        built["process"]["PDK"] == technology.KIT
        and built["process"]["PDK_VERSION"] == doc["revisions"][0]
        and built["process"]["FLOW_VERSION"] == "3.1.0rc1"
        and built["tiles"] == "1x1"
        and len(set(built["prechecks"])) == len(built["prechecks"]) == 10
        and "KLayout SG13CMOS5L DRC" in built["prechecks"]
        and built["gate_result"] == project.SIGNATURE
        and built["lvs"] == "unique macro match with black-box standard cells",
        "unsupported macro scope",
    )
    require(built["reported_warning_codes"]["PDN-1051"] == 1, "power warning changed")
    layouts = doc["layouts"]
    margins = density(selection, layouts)
    result = {
        "build_run": built["pin"]["run"],
        "process_run": receipt["pin"]["run"],
        "process_manifest_sha256": receipt["pin"]["manifest_sha256"],
        "process": built["process"]["PDK"],
        "build_pdk": built["process"]["PDK_VERSION"],
        "isolated_deck_pdk": doc["revisions"][1],
        "isolated_checks": layouts["bare"]["drc"]["checks"],
        "macro_prechecks": len(built["prechecks"]),
        "macro_lvs": built["lvs"],
        "power": {
            "schematic_ports": layouts["bare"]["inventory"]["ports"][:2],
            "powered_netlist_sha256": doc["netlists"][PNL],
            "PDN-1051": built["reported_warning_codes"]["PDN-1051"],
            "integrated_supply_verified": False,
        },
        "drawing_control_gds_sha256": doc["streams"]["drawing"],
    }
    for key, label in (("bare", "issued"), ("filler", "detached_fill")):
        layout = layouts[key]
        result[label] = {
            "gds_sha256": doc["streams"][key],
            "isolated_markers": layout["drc"]["markers"],
            "density_margin_nm2": margins[key],
            "device_lvs_matches": devices(layout),
        }
    result["issued"].update(
        net_sha256=built["net_sha256"],
        spef_sha256=built["spef_sha256"],
        sdc_sha256=built["sdc_sha256"],
    )
    return result


def common_inputs():
    # Native readers load pins at import. Keep import failures inside the HOLD path.
    from characterization.shuttle27 import technology

    from .. import carrier, routed

    require(tuple(routed.selection()) == MODES, "original E quartet")
    require(routed.read_spec().PLAN == carrier.stage.PLAN, "layout registration")
    technology.check()


def reason(exc):
    if isinstance(exc, OSError) and exc.filename:
        return type(exc).__name__ + " " + str(exc.filename).split("/")[-1]
    return f"{type(exc).__name__} {exc}"


def audit():
    rows = {m: {"decision": "HOLD", "missing": list(MISSING)} for m in MODES}
    try:
        common_inputs()
    except INPUT_ERRORS as exc:
        for row in rows.values():
            row["error"] = reason(exc)
    else:
        for mode, row in rows.items():
            try:
                row["evidence"] = inspect(mode)
            except INPUT_ERRORS as exc:
                row["error"] = reason(exc)
    return {
        "schema": "sv-e-hold-1",
        "decision": "HOLD",
        "approved_for_submission": False,
        "physical": False,
        "archive_checks_passed": all("evidence" in row for row in rows.values()),
        "layouts": rows,
        "required_evidence": MISSING,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify-stdin",
        action="store_true",
        help="compare a saved JSON report byte for byte with the fresh audit",
    )
    args = parser.parse_args()
    report = audit()
    if args.verify_stdin:
        current = formatted(report)
        report["saved_report_matches"] = (
            sys.stdin.buffer.read(len(current) + 1) == current
        )
    sys.stdout.buffer.write(formatted(report))
    return (
        0
        if report["archive_checks_passed"] and report.get("saved_report_matches", True)
        else 1
    )


if __name__ == "__main__":
    sys.exit(main())
