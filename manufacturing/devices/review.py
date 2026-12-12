"""Attach only the applicable evidence to inert review kits. Never edit the embedded ZIP."""

import json

from manufacturing.density.audit import audit as screens
from manufacturing.density.compute import HERE as COVERAGE
from manufacturing.density.compute import TARGET
from manufacturing.records import TOP, digest, formatted, from_zip, require

from .audit import records, validate
from .schematic import HERE

PACKAGES = {
    "reference": "sv1",
    "counter_two": "counter_two",
    "dual": "dual",
    "toggle_area": "toggle_area",
    "practice": "practice",
    "accumulator": "accumulator_area",
}
PREFIX = "checks/devices/"


def evidence(target, stream):
    require(target in PACKAGES, "unknown review kit")
    label = PACKAGES[target]
    if label == "accumulator_area":
        root = TARGET.with_suffix("")
        original = (root / "manifest.json").read_bytes()
        pins = json.loads(original)["files"]
        inputs = {
            key: (root / key).read_bytes()
            for key in ("inventory.json", "deep.json", "drc.json")
        }
        require(
            all(digest(data) == pins["audit/" + key] for key, data in inputs.items()),
            "one-tile device record changed",
        )
        inv = json.loads(inputs["inventory.json"])
        report = json.loads(inputs["deep.json"])
        rules = inputs["drc.json"]
        rule_index = original
    else:
        inventory = records("suite")
        inv = inventory[label + "/inventory.json"]
        report = inventory[label + "/deep.json"]
        original = (HERE / "suite/manifest.json").read_bytes()
        rules = (HERE / "drc" / (label + ".json")).read_bytes()
        rule_index = (HERE / "drc/manifest.json").read_bytes()
    result = validate(label, inv, report)
    coverage = screens()[label]
    require(
        result["gds_sha256"] == coverage["gds"] == stream
        and not result["has_electrical_exception"],
        "not this reviewed stream",
    )
    files = {
        "inventory.json": formatted(inv),
        "deep.json": formatted(report),
        "device-manifest.json": original,
        "drc.json": rules,
        "drc-manifest.json": rule_index,
        "bound.json": formatted(coverage),
        "bound-manifest.json": (COVERAGE / "records/manifest.json").read_bytes(),
        "protocol.md": (HERE / "protocol.md").read_bytes(),
        "drc-plan.md": (HERE / "drc-plan.md").read_bytes(),
        "rectangles.md": (COVERAGE / "plan.md").read_bytes(),
    }
    flat = "not tested on this stream"
    if label == "sv1":
        rows = records("flat")
        files.update({"port-check/" + k: formatted(v) for k, v in rows.items()})
        files["port-check/manifest.json"] = (HERE / "flat/manifest.json").read_bytes()
        flat = "original failed, child-text diagnostic passed"
    area = coverage["height_nm"] * coverage["width_nm"]
    ceiling = (coverage["upper_nm2"] * 1000000 + area - 1) // area
    summary = {
        "decision": "HOLD",
        "gds_sha256": stream,
        "original_hierarchical_lvs": "match",
        "rejected_schematic_mutations": 2,
        "original_flat_lvs": flat,
        "block_drc": "failed",
        "minimum_global_density_markers": ["M2.j", "M3.j", "M4.j", "TM1.c"],
        "m2_rectangular_fill": coverage["decision"],
        "m2_upper_1e4_percent": ceiling,
        "submitted": False,
        "hardware_measured": False,
        "waivers": [],
    }
    note = f"""
## Open integration checks

**HOLD**. On the exact GDS, hierarchical device LVS matched and rejected two schematic faults. Flat LVS status is “{flat}”. The separate complete public IHP runner reported four global density violations (M2, M3, M4 and TM1). The design is an isolated block. The rectangular-fill bound on M2 is {ceiling / 10000:.4f}% against 35%. Its outcome is “{coverage["decision"]}”. A bound above threshold does not demonstrate feasibility.

See checks/devices/ for comparisons, raw rule outcomes and method limits. The diagnostic layout is absent. Resolve fill responsibilities and port handling with the integrator, check the assembled die, and repeat extraction, timing, power, DRC and LVS. Freeze the actual geometry and obtain explicit approval before submission or expenditure.
"""
    return summary, {PREFIX + k: v for k, v in files.items()}, note.encode()


def identify(body):
    meta = json.loads(body["review.json"])
    target = meta.get("variant", meta.get("role"))
    stream = digest(
        from_zip(body["original/tt_submission.zip"])["tt_submission/" + TOP + ".gds"]
    )
    require(
        meta["gds_sha256"] == stream
        and meta["approved_for_submission"] is False
        and meta["physical_observations"] == 0,
        "review identity",
    )
    return meta, evidence(target, stream)


def attach(body):
    meta, (summary, files, note) = identify(body)
    require(
        "device_review" not in meta and not set(files) & set(body),
        "duplicate device reports",
    )
    body.update(files)
    body["review.json"] = formatted({**meta, "device_review": summary})
    body["README.md"] += note


def verify_package(body):
    meta, (summary, files, note) = identify(body)
    require(
        meta.get("device_review") == summary
        and body["README.md"].endswith(note)
        and {k: v for k, v in body.items() if k.startswith(PREFIX)} == files,
        "altered device evidence",
    )
