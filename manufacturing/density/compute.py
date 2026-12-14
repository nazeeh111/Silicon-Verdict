"""Calculate a conditional upper bound and the supporting geometry counters."""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from manufacturing.devices.run import TOOL
from manufacturing.devices.sources import GDS, MODELS, binding, original
from manufacturing.records import TOP, digest, formatted, require, verify

from .stream import boxes

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NAMES = (*MODELS, "accumulator_area")
BUILD = ROOT / "build/density"
TARGET = ROOT / "asic/accumulator/silicon-checks/area.json"


def scope(key):
    if key in ("panel_base", "panel_exchange", "panel_mask"):
        from manufacturing.panels import bounds

        mode = key.removeprefix("panel_")
        root, _ = bounds.locations(mode)
        return json.loads((root / (mode + ".json")).read_bytes())["gds"]
    if key.startswith("outline_"):
        from bench.lineage.outline.sources import inspect

        return inspect(key.removeprefix("outline_"))[0]["gds_sha256"]
    if key in ("monitor_calibration", "monitor_later"):
        from manufacturing.monitor import inspect

        return inspect(key.removeprefix("monitor_"))[0]["gds_sha256"]
    if key == "practice_calibration":
        from manufacturing.calibration import PUBLIC

        return json.loads(PUBLIC.read_bytes())["gds_sha256"]
    if key == "accumulator_two":
        return json.loads((ROOT / "asic/recurrence/silicon-checks/two.json").read_bytes())["gds"]
    if key == "accumulator_area":
        return json.loads(TARGET.read_bytes())["gds"]
    return binding(key)[1]["gds_sha256"]


def load(key, fetch):
    if key == "sv1":
        payload = verify()[0][1][GDS]
    elif key == "accumulator_area":
        from manufacturing.records import tree

        witness = json.loads((ROOT / "asic/accumulator/input/area.json").read_bytes())
        files = tree(witness["evidence"], fetch)
        require(
            digest(files["manifest.json"]) == witness["manifest_sha256"],
            "different one-tile source",
        )
        payload = files[GDS]
    else:
        payload = original(key, fetch)[GDS]
    require(digest(payload) == scope(key), "different layout")
    return payload


def project(key, raw, where):
    from klayout import db

    require(db.__version__ == TOOL, "different reader")
    path = where / (key + ".gds")
    path.write_bytes(raw)
    layout = db.Layout()
    layout.read(str(path))
    top = layout.top_cell()
    box = top.bbox()
    require(
        layout.dbu == 0.001 and top.name == TOP and box.left == box.bottom == 0,
        "scope changed",
    )
    # The density deck uses prBoundary, then EdgeSeal, then extent.
    # Reject any override, pre-existing filler, slit or exclusion.
    used = {(x.layer, x.datatype) for x in layout.layer_infos()}
    require(not ({(189, 0), (39, 4), (160, 0)} & used), "unexpected integration")
    layers = {}
    for n, name in ((8, "M1"), (10, "M2"), (30, "M3"), (50, "M4"), (126, "TM1")):
        require(not ({(n, k) for k in (22, 23, 24)} & used), "manual context required")
        geom = db.Region(top.begin_shapes_rec(layout.layer(n, 0))).merged()
        require((geom - db.Region(box)).is_empty(), "outside extent")
        layers[name] = geom.area()
    actual = db.Region(top.begin_shapes_rec(layout.layer(10, 0))).merged()
    ordered = sorted(boxes(raw))
    other = db.Region()
    for q in ordered:
        other.insert(db.Box(*q))
    require((actual ^ other).is_empty(), "different M2 drawings")
    pieces = actual.decompose_trapezoids_to_region()
    require((actual ^ pieces).is_empty(), "decomposition changed geometry")
    rect = []
    for p in pieces.each():
        require(p.is_box(), "non-rectangular M2 component")
        b = p.bbox()
        rect.append((b.left, b.bottom, b.right, b.top))
    require(
        sum((c - a) * (d - b) for a, b, c, d in rect) == layers["M2"],
        "non-disjoint pieces",
    )
    return {
        "width_nm": box.right,
        "height_nm": box.top,
        "metals_nm2": layers,
        "rectangles": len(ordered),
        "geometry_sha256": digest(formatted(ordered)),
    }, sorted(rect)


def compile_grid(work, strict=False):
    exe = work / "grid"
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-O3",
            "-Wall",
            "-Wextra",
            "-Werror",
            *(["-DSV_STRICT_FILL"] if strict else []),
            str(HERE / "grid.cpp"),
            "-o",
            str(exe),
        ],
        check=True,
    )
    return exe


def apply(exe, w, h, rect):
    body = "".join(" ".join(map(str, r)) + "\n" for r in [(w, h, len(rect)), *rect])
    result = subprocess.check_output([exe], input=body, text=True, timeout=2400)
    drawn, feasible, envelope, rows, columns = map(int, result.split())
    upper = drawn + min(rows, columns)
    return {
        "drawn_nm2": drawn,
        "origins": feasible,
        "envelope_nm2": envelope,
        "rows_nm2": rows,
        "columns_nm2": columns,
        "upper_nm2": upper,
        "decision": "insufficient" if 100 * upper < 35 * w * h else "inconclusive",
    }


def calculate(key, exe, where, fetch):
    raw = load(key, fetch)
    shape, rect = project(key, raw, where)
    measures = apply(exe, shape["width_nm"], shape["height_nm"], rect)
    require(measures["drawn_nm2"] == shape["metals_nm2"]["M2"], "metal count changed")
    return dict(
        gds=digest(raw),
        design=key,
        reader=TOOL,
        plan=digest((HERE / "plan.md").read_bytes()),
        physical=False,
        approved=False,
        **shape,
        **measures,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--check", action="store_true")
    p.add_argument("--design", choices=(*NAMES, "all"), default="all")
    a = p.parse_args()
    BUILD.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=BUILD, ignore_cleanup_errors=True) as tmp:
        exe = compile_grid(Path(tmp))
        for key in NAMES if a.design == "all" else [a.design]:
            record = calculate(key, exe, Path(tmp), a.fetch)
            print(json.dumps(record, sort_keys=True, separators=(",", ":")), flush=True)
            data = formatted(record)
            out = BUILD / (key + ".json")
            if a.check:
                require(
                    data == (HERE / "records" / out.name).read_bytes(),
                    "bound changed for " + key,
                )
            out.write_bytes(data)
