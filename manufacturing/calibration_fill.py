"""Diagnose rectangular fill on a separate copy of a calibration layout."""

from argparse import ArgumentParser
from pathlib import Path
import json
import shutil
import struct

from .calibration import BASE, REPORTS, WORK, inspect
from .calibration_devices import LABEL, SOURCE, validate
from .density import compute, conservative, place
from .devices import audit, drc, run
from .devices.sources import GDS
from .records import REV, digest, formatted, require

POLICY = BASE / "fill.md"
RECORDS = REPORTS / "diagnostic"
OUT = WORK / "diagnostic"
NAMES = ("density", "rectangles", "comparisons")


def recover(raw, new, proof):
    a = proof["position"]
    b = a + proof["length"]
    patch = new[a:b]
    require(
        digest(patch) == proof["sha256"] and new[:a] + new[b:] == raw,
        "original GDS not recoverable",
    )
    layers = {n: key for key, n in place.LEVELS.items()}
    boxes = {k: [] for k in place.LEVELS}
    for record in struct.iter_unpack(">10H10i2H", patch):
        require(record[4] in layers, "unexpected metal")
        boxes[layers[record[4]]].append([record[i] for i in (10, 11, 14, 15)])
    require(place.insert(raw, boxes) == (new, proof), "unexpected data in filler")
    return boxes


def build(fetch, pdk):
    validate()
    source, inputs, _ = inspect(fetch)
    return reproduce(source, inputs, OUT, LABEL, POLICY, SOURCE, pdk)


def reproduce(source, inputs, output, label, policy, reference, pdk):
    """The same construction, rule deck and transistor tests on one identified copy."""
    raw = inputs[GDS]
    output.mkdir(parents=True, exist_ok=False)
    prior = json.loads((reference / "bound.json").read_bytes())
    info, rect = compute.project(label, raw, output)
    require(
        all(prior[k] == v for k, v in info.items()) and digest(raw) == prior["gds"],
        "different geometry",
    )
    if pdk:
        layers = pdk / "ihp-sg13cmos5l/libs.tech/klayout"
        params = output / "params"
        params.mkdir()
        for name in conservative.PINS:
            sub = (
                "tech/drc/rule_decks"
                if "default" in name
                else "python/sg13cmos5l_pycell_lib"
            )
            shutil.copyfile(layers / sub / name, params / name)
        conservative.sources(params)
    exe = compute.compile_grid(output, strict=True)
    conservative.trials(exe)
    limit = compute.apply(exe, info["width_nm"], info["height_nm"], rect)
    print("Strict upper bound", limit, flush=True)
    prog = output / "place"
    place.compile_placer(prog)
    diag = place.attempt(label, pdk, False, prog, prior, pdk is not None)
    layout = (output / label / "layout.gds").read_bytes()
    boxes = recover(raw, layout, diag["insert"])
    report = dict(
        schema="sv-calibration-geometry-1",
        physical=False,
        submitted=False,
        policy=digest(policy.read_bytes()),
        original_run=source["run"],
        strict_bound=limit,
        parameters=conservative.TEST,
        files=conservative.PINS,
        diagnostic=diag,
        decision="HOLD",
    )
    dest = output / "reports"
    dest.mkdir()
    (dest / "rectangles.json").write_bytes(formatted(boxes))
    (dest / "density.json").write_bytes(formatted(report))
    if pdk:
        shutil.copyfile(output / label / "comparisons.json", dest / "comparisons.json")
        verify_result(dest, raw, reference, label, policy)
    print("Diagnostic only", digest(layout), flush=True)
    return dest


def verify(folder, raw=None):
    validate()
    verify_result(folder, raw, SOURCE, LABEL, POLICY)


def verify_result(folder, raw, reference, label, policy):
    doc = json.loads((folder / "density.json").read_bytes())
    boxes = json.loads((folder / "rectangles.json").read_bytes())
    geometry = json.loads((reference / "bound.json").read_bytes())
    comparison = json.loads((folder / "comparisons.json").read_bytes())
    stock = json.loads((reference / "deep.json").read_bytes())
    inventory = json.loads((reference / "inventory.json").read_bytes())
    stock_drc = json.loads((reference / "drc.json").read_bytes())
    info = doc["diagnostic"]
    require(
        doc["schema"] == "sv-calibration-geometry-1"
        and doc["physical"]
        is doc["submitted"]
        is info["physical"]
        is info["approved"]
        is info["operational"]
        is info["postfill_pex"]
        is False
        and doc["decision"] == "HOLD"
        and info["diagnostic_only"] is True
        and doc["policy"] == digest(policy.read_bytes())
        and info["design"] == label
        and doc["original_run"] == stock_drc["run"]
        and doc["parameters"] == conservative.TEST
        and doc["files"] == conservative.PINS
        and info["policy"] == digest((compute.HERE / "placement.md").read_bytes())
        and info["original"] == geometry["gds"] != info["diagnostic"],
        "diagnostic use only",
    )
    if raw is not None:
        new, proof = place.insert(raw, boxes)
        require(
            digest(raw) == info["original"]
            and digest(new) == info["diagnostic"]
            and info["insert"] == proof
            and recover(raw, new, proof) == boxes,
            "unexpected diagnostic source",
        )
    area = geometry["width_nm"] * geometry["height_nm"]
    strict = doc["strict_bound"]
    require(
        strict["drawn_nm2"] == geometry["drawn_nm2"]
        and strict["upper_nm2"]
        == strict["drawn_nm2"] + min(strict["rows_nm2"], strict["columns_nm2"])
        and strict["upper_nm2"] <= geometry["upper_nm2"]
        and strict["decision"]
        == (
            "insufficient" if 100 * strict["upper_nm2"] < 35 * area else "inconclusive"
        ),
        "different upper limit",
    )
    require(
        boxes.keys() == info["layers"].keys() == place.LEVELS.keys(), "layer scopes"
    )
    for name, rect in boxes.items():
        facts = info["layers"][name]
        lo, hi, step, margin, _ = place.VIEWS[facts["policy"]]
        require(
            facts["count"] == len(rect)
            and digest(formatted(rect)) == facts["rectangles_sha256"]
            and sum(map(place.square_area, rect)) + geometry["metals_nm2"][name]
            == facts["total_nm2"]
            and all(
                lo <= c - a <= hi
                and lo <= d - b <= hi
                and min(a, b) >= margin
                and c <= geometry["width_nm"] - margin
                and d <= geometry["height_nm"] - margin
                and all(q % step == 0 for q in (a, b, c, d))
                for a, b, c, d in rect
            ),
            "invalid geometry",
        )
        print(name, facts["policy"], round(100 * facts["total_nm2"] / area, 5), "%")
    rules = info["rules"]
    require(
        rules["diagnostic_only"] is True
        and rules["revision"] == REV
        and rules["gds"] == info["diagnostic"]
        and rules["run"] == stock_drc["run"]
        and rules["main_deck"] == drc.MAIN
        and rules["runner"] == drc.RUNNER
        and rules["tool"] == run.TOOL
        and rules["checks"] == stock_drc["checks"]
        and rules["decision"] == "HOLD"
        and rules["physical"] is rules["authorized"] is False
        and rules["runner_exit"] == int(rules["markers"] > 0)
        and rules["markers"]
        == sum(sum(r.values()) for r in rules["violations"].values()),
        "rule results",
    )
    lvs = info["lvs"]
    modified = dict(inventory, gds_sha256=info["diagnostic"])
    audit.validate_comparison(
        {"gds_sha256": info["diagnostic"]},
        modified,
        dict(stock, inventory_sha256=digest(formatted(modified)), results=comparison),
    )
    require(
        lvs["original_pairs"] == digest(formatted(stock["results"]))
        and lvs["new_pairs"] == digest(formatted(comparison))
        and lvs["identical"] is (stock["results"] == comparison)
        and lvs["outcomes"] == {k: v["match"] for k, v in comparison.items()},
        "device comparison",
    )
    print(
        "Diagnostic copy",
        rules["markers"],
        "markers, same device result",
        lvs["identical"],
        "HOLD.",
    )


def audit_record(raw=False, fetch=False):
    from .records import tree

    material = (RECORDS / "manifest.json").read_bytes()
    require(
        digest(material)
        == "21324db031edb727810a3774312bda3a0ea11dbd0b11ee2d680934e8c0c2dcec",
        "unknown diagnostic archive",
    )
    doc = json.loads(material)
    names = {
        "audit/" + n + ".json": (RECORDS / (n + ".json")).read_bytes() for n in NAMES
    }
    require(
        doc["files"] == {key: digest(v) for key, v in names.items()}
        and doc["conclusion"] == "success"
        and doc["path"] == ".github/workflows/calibration-fill.yml",
        "published filler record drift",
    )
    original = None
    if raw or fetch:
        public = tree("8f1a7319e09649ff852735923c3df8001319b7ab", fetch)
        require(
            public["manifest.json"] == material
            and all(public[k] == v for k, v in names.items()),
            "different public report",
        )
        original = inspect(fetch)[1][GDS]
    verify(RECORDS, original)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--pdk", type=Path)
    cli.add_argument("--geometry", action="store_true")
    args = cli.parse_args()
    if args.pdk or args.geometry:
        build(args.fetch, args.pdk.resolve() if args.pdk else None)
    else:
        audit_record(args.raw, args.fetch)
