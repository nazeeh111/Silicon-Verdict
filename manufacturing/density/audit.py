"""Check rule receipts and integer bounds on the immutable layout population."""

import argparse
import json

from manufacturing.devices.audit import records
from manufacturing.devices.drc import MAIN, RUNNER
from manufacturing.devices.run import TOOL
from manufacturing.devices.schematic import HERE as DEVICES
from manufacturing.devices.sources import MODELS, binding
from manufacturing.records import REV, TOP, digest, require

from .compute import HERE, NAMES, TARGET, scope

MANIFEST = "044e00bcc1048bc7790b2a8617cd6c50f90a86f0ce5426ebaef5292d77828e79"
CATEGORIES = "460c156d3e8cd630d35a04e70c96cde9c1b82841c6698f1c4cc7102ea4bd0c43"
RULES = {"M2.j": 35, "M3.j": 35, "M4.j": 35, "TM1.c": 25}


def verify_drc(label, data):
    run = (
        json.loads(TARGET.read_bytes())["run"]
        if label == "accumulator_area"
        else binding(label)[1]["run"]
    )
    require(
        data["authorized"] is data["physical"] is False
        and data["decision"] == "HOLD"
        and data["design"] == label
        and data["tool"] == TOOL
        and data["revision"] == REV
        and data["runner"] == RUNNER
        and data["main_deck"] == MAIN
        and data["run"] == run
        and data["gds"] == scope(label)
        and data["protocol"] == digest((DEVICES / "drc-plan.md").read_bytes()),
        "wrong source or decision",
    )
    require(
        data["category_instances"] == 579
        and data["category_names_sha256"] == CATEGORIES
        and data["checks"] == ["main", "antenna", "density", "sg13cmos5l_maximal"],
        "rule coverage",
    )
    require(
        type(data["runner_exit"]) is int
        and data["runner_exit"] == 1
        and data["markers_present"] is True
        and data["markers"] == len(RULES)
        and data["violations"] == {k: {TOP: 1} for k in RULES}
        and set(data["descriptions"]) == set(RULES)
        and all(
            "Min. global " in data["descriptions"][name]
            and f"{limit}.00." in data["descriptions"][name]
            for name, limit in RULES.items()
        ),
        "rule markers changed",
    )


def verify_result(label, row):
    require(
        row["design"] == label
        and row["reader"] == TOOL
        and row["gds"] == scope(label)
        and row["physical"] is row["approved"] is False
        and row["plan"] == digest((HERE / "plan.md").read_bytes()),
        "bound scope",
    )
    width, height = row["width_nm"], row["height_nm"]
    expected = (
        (202080, 154980)
        if label == "accumulator_area"
        else ((419520, 313740) if label.startswith("phase_four") else (202080, 313740))
    )
    require((width, height) == expected, "outline changed")
    area = width * height
    layers = row["metals_nm2"]
    upper = row["upper_nm2"]
    require(
        set(layers) == {"M1", "M2", "M3", "M4", "TM1"}
        and layers["M2"] == row["drawn_nm2"]
        and 35 * area <= 100 * layers["M1"] <= 60 * area
        and layers["TM1"] == 0
        and all(
            100 * layers[k.split(".")[0]] < percent * area
            for k, percent in RULES.items()
        ),
        "density disagrees with markers",
    )
    require(
        all(
            type(a) is int and a % 25 == 0 and a >= 0
            for a in (
                upper,
                row["drawn_nm2"],
                row["envelope_nm2"],
                row["rows_nm2"],
                row["columns_nm2"],
            )
        )
        and 0 < row["origins"] <= (width // 5 - 199) * (height // 5 - 199)
        and 0 < row["rectangles"] < 100000
        and len(row["geometry_sha256"]) == 64
        and max(row["rows_nm2"], row["columns_nm2"])
        <= row["envelope_nm2"]
        <= area - layers["M2"]
        and upper == layers["M2"] + min(row["rows_nm2"], row["columns_nm2"]),
        "integer counter inconsistency",
    )
    want = "insufficient" if 100 * upper < 35 * area else "inconclusive"
    require(row["decision"] == want, "inconsistent bound decision")
    return want


def audit(raw=False, fetch=False):
    folder = HERE / "records"
    bits = (folder / "manifest.json").read_bytes()
    require(digest(bits) == MANIFEST, "sweep manifest changed")
    pins = json.loads(bits)["files"]
    require(set(pins) == set(NAMES), "missing model")
    rules = records("drc", raw, fetch)
    first = records("drc_first", raw, fetch)
    require(
        set(rules) == {k + ".json" for k in MODELS}
        and first == {"sv1.json": rules["sv1.json"]},
        "different SV1 outcome",
    )
    # The one-tile build is captured independently. Check the separate receipt.
    dest = TARGET.with_suffix("")
    single = (dest / "drc.json").read_bytes()
    manifest = (dest / "manifest.json").read_bytes()
    require(
        digest(manifest)
        == "88d1470dc57324af7588a9e76a7bc6051fc50c91c31021a2be9b76abfc9e04c0",
        "one-tile source changed",
    )
    ref = json.loads(manifest)
    require(
        ref["conclusion"] == "success"
        and ref["files"]["audit/drc.json"] == digest(single),
        "one-tile outcome",
    )
    rules["accumulator_area.json"] = json.loads(single)
    data = {}
    for key, h in pins.items():
        filename = key + ".json"
        doc = (folder / filename).read_bytes()
        require(digest(doc) == h, "changed sweep record")
        row = json.loads(doc)
        verify_drc(key, rules[filename])
        verify_result(key, row)
        data[key] = row
    require(
        {k for k, v in data.items() if v["decision"] == "insufficient"}
        == {"sv1", "counter_two", "toggle_delay"},
        "decision change",
    )
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    results = audit(**vars(p.parse_args()))
    for key, v in results.items():
        area = v["width_nm"] * v["height_nm"]
        print(
            f"{key:18} M2 <= {(v['upper_nm2'] * 1000000 + area - 1) // area / 10000:.4f}%   {v['decision']}"
        )
    print(
        "Verified 12 block receipts with 48 density markers. Three rectangular-fill obstructions. HOLD."
    )
