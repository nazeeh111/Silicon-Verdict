"""Repeat layout, device and isolated-metal checks. Keep every geometry on hold."""

import json
from argparse import ArgumentParser
from pathlib import Path
from shutil import copyfile

from manufacturing import calibration_devices as device
from manufacturing import calibration_fill as fill
from manufacturing.monitor_devices import FILES, compare
from manufacturing.records import require

from . import sources, stage

WORK = sources.ROOT / "build/outline-devices"


def summarize(shape, record):
    diag = record["diagnostic"]
    w, h = stage.SIZES[shape]
    area = w * h
    ratios = {k: r["total_nm2"] for k, r in diag["layers"].items()}
    conservative = all(
        diag["layers"][layer]["policy"] == ("top" if layer == "TM1" else "strict")
        for layer in ("M2", "M3", "M4", "TM1")
    )
    complete = all(
        (25 if k == "TM1" else 35) * area
        <= 100 * v
        <= (70 if k == "TM1" else 60) * area
        for k, v in ratios.items()
    )
    bound = record["strict_bound"]
    require(
        not conservative or ratios["M2"] <= bound["upper_nm2"],
        "counterexample to bound",
    )
    rules = diag.get("rules", {}).get("markers")
    matched = diag.get("lvs", {}).get("identical")
    return {
        "area_nm2": area,
        "m2_upper_nm2": bound["upper_nm2"],
        "strict_m2_impossible": bound["decision"] == "insufficient",
        "diagnostic_covered_nm2": ratios,
        "strict_construction": conservative
        and complete
        and matched is True
        and rules == 0,
        "conservative_parameters": conservative,
        "coverage": complete,
        "markers": rules,
        "hierarchy_match": matched,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


def measure(shape, pdk=None, fetch=False):
    origin, files = sources.inspect(shape, fetch)
    key = "outline_" + shape
    project = WORK / key
    reference = sources.BASE / shape / "devices"
    original = device.build_single(key, origin, files, project, reference, pdk, fetch)
    bound = json.loads((original / "bound.json").read_bytes())
    require(
        (bound["width_nm"], bound["height_nm"]) == stage.SIZES[shape],
        "wrong GDS outline",
    )
    diag = fill.reproduce(
        origin,
        files,
        project / "diagnostic",
        key,
        stage.ROOT / "plan.md",
        original,
        pdk,
    )
    dest = WORK / "reports" / key
    dest.mkdir(parents=True, exist_ok=False)
    for folder in (original, diag):
        for item in folder.glob("*.json"):
            require(
                item.stem in FILES and not (dest / item.name).exists(),
                "unexpected output",
            )
            if (reference / item.name).is_file():
                compare(item, reference / item.name, pdk is not None)
            copyfile(item, dest / item.name)
    expected = set(FILES) if pdk else {"inventory", "bound", "density", "rectangles"}
    require({p.stem for p in dest.iterdir()} == expected, "incomplete diagnostics")
    control = json.loads((dest / "density.json").read_bytes())
    if shape == "1x2":
        prior = stage.monitor.BASE / "monitor/later/devices"
        base = json.loads((prior / "density.json").read_bytes())
        require(
            control["strict_bound"] == base["strict_bound"]
            and control["diagnostic"]["layers"] == base["diagnostic"]["layers"]
            and control["diagnostic"]["diagnostic"] == base["diagnostic"]["diagnostic"]
            and (prior / "rectangles.json").read_bytes()
            == (dest / "rectangles.json").read_bytes(),
            "different diagnostic results on reference",
        )
    print(shape, summarize(shape, control), flush=True)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("shapes", nargs="+", choices=stage.SIZES)
    p.add_argument("--pdk", type=Path)
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    for k in a.shapes:
        measure(k, a.pdk.resolve() if a.pdk else None, a.fetch)
