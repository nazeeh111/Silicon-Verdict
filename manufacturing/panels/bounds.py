"""Independent integer measurements of unmodified IHP layouts."""

import argparse
import json
import tempfile
from pathlib import Path

from manufacturing.density import compute, place, stream, strips
from manufacturing.devices.sources import GDS
from manufacturing.records import digest, formatted, require, tree

BASE = Path(__file__).resolve().parent
MODES = ("base", "exchange", "mask")
MATCHED = ("mixed", "swapped")
ALL_MODES = MODES + MATCHED
SINGLE = ("four", "exchange4")
GEOMETRIES = ALL_MODES + SINGLE
PREVIOUS = (
    "carryspan",
    "carryflipspan",
    "carryspace",
    "carryflipspace",
    "carrysquare",
    "carryflipsquare",
    "carryseven",
    "carryflipseven",
    "offset",
    "offsetwide",
    "offsetswapwide",
)
REPEATED = ("carryjoint", "carryflipjoint", "carryjoint60", "carryflipjoint60")
TILES = ("carrytile", "carryfliptile", "carryrace", "carryfliprace", "carrybase", "carryflipbase")
PER_LAYOUT = REPEATED + TILES
DELAYED = PREVIOUS + PER_LAYOUT
TILE_PLAN = "b58dd86932c9d51d4efee1d9f18454e214c91863f64cd065fea796007e032cdc"
DELAYED_PLAN = "824e65a2449a8edf3d2e68e591dec09702df96e410683b82bf0be4c7956b9d93"
LINE_DATA = BASE / "delayed.json"
SIZE = (202080, 313740)
AREAS = BASE / "bounds.json"


def size(mode):
    if mode in DELAYED:
        from asic.carryline.devices import LAYOUTS as records

        return {"1x1": (202080, 154980), "1x2": SIZE, "2x2": (419520, 313740)}[
            records[mode][2]
        ]
    require(mode in GEOMETRIES, "unknown block")
    return (202080, 154980) if mode in SINGLE else SIZE


def table(mode):
    require(mode in GEOMETRIES, "design")
    if mode in SINGLE:
        return BASE / "single.json"
    return BASE / "matched.json" if mode in MATCHED else AREAS


def locations(mode):
    if mode in DELAYED:
        from asic.carryline.devices import LAYOUTS as records
        from asic.carryline.devices import RECORDS as device

        return device, compute.ROOT / "asic" / records[mode][0]
    require(mode in GEOMETRIES, "design")
    name = (
        "mixed" if mode in MATCHED else ("product" if mode == "mask" else "deployment")
    )
    if mode in SINGLE:
        name = "fourway"
    base = compute.ROOT / "asic" / name
    device = base / "silicon-checks"
    files = base / "records" / "launch"
    return device, files


def package(mode, fetch=False):
    if mode in DELAYED:
        from asic.carryline import devices

        source, _ = devices.record(mode, fetch)
        files = devices.inputs(mode)[2]
        baseline = json.loads((devices.RECORDS / (mode + ".json")).read_bytes())
        require(
            source["gds_sha256"] == baseline["gds"] == digest(files[GDS])
            and source["run"] == baseline["run"]
            and baseline["physical"] is False,
            "delayed-data layout",
        )
        return files, baseline["run"], baseline["devices"]
    device, files = locations(mode)
    report = json.loads((files / (mode + "-report.json")).read_bytes())
    lock = json.loads((files / (mode + ".json")).read_bytes())
    panel = json.loads((device / (mode + ".json")).read_bytes())
    require(
        report["run_receipt"] == lock
        and report["physical"] is report["approved_for_submission"] is False
        and report["stage"] == mode
        and report["tiles"] == ("1x1" if mode in SINGLE else "1x2")
        and report["gds_sha256"] == panel["gds"]
        and report["run"] == panel["run"]
        and panel["physical"] is False,
        "design mismatch",
    )
    data = tree(lock["evidence"], fetch)
    manifest = data["manifest.json"]
    recorded = json.loads(manifest)
    require(
        lock["manifest_sha256"] == digest(manifest)
        and recorded["conclusion"] == "success"
        and lock["revision"] == recorded["head_sha"]
        and recorded["html_url"] == report["run"]
        and recorded["files"][GDS] == digest(data[GDS]) == panel["gds"],
        "layout identity",
    )
    return data, panel["run"], panel["devices"]


def evaluate(mode, work, fetch=False):
    gds = package(mode, fetch)[0][GDS]
    metal = sorted(stream.boxes(gds))
    pieces = list(strips.strips(metal))
    width, height = size(mode)
    require(
        all(0 <= a < c <= width and 0 <= b < d <= height for a, b, c, d in pieces),
        "drawing outside tile",
    )
    area = sum(map(place.square_area, pieces))
    out = {}
    for name in ("manual", "strict"):
        counted = compute.apply(
            compute.compile_grid(work, name == "strict"), width, height, pieces
        )
        require(counted["drawn_nm2"] == area, "different union")
        out[name] = counted
        print(
            mode,
            name,
            round(100 * area / (width * height), 5),
            round(100 * counted["upper_nm2"] / (width * height), 5),
            counted["decision"],
            flush=True,
        )
    return {
        "mode": mode,
        "gds": digest(gds),
        "raw": len(metal),
        "width_nm": width,
        "height_nm": height,
        "pieces": len(pieces),
        "geometry": digest(formatted(metal)),
        "union": digest(formatted(pieces)),
        "bounds": out,
        "approved": False,
        "physical": False,
    }


def drawing_plan(mode):
    require(
        mode in DELAYED and digest((BASE / "delayed.md").read_bytes()) == DELAYED_PLAN,
        "study scope",
    )
    if mode in TILES:
        from asic.carrytile import stage

        require(
            tuple(TILES) == stage.MODES
            and digest((stage.HERE / "plan.md").read_bytes()) == stage.PLAN
            and digest((stage.HERE / "device-plan.md").read_bytes()) == TILE_PLAN,
            "two-lane protocol",
        )
        return digest(formatted([DELAYED_PLAN, stage.PLAN, TILE_PLAN]))
    if mode in REPEATED:
        from asic.carryjoint import stage

        require(
            digest((stage.HERE / "plan.md").read_bytes()) == stage.PLAN,
            "repeated study protocol",
        )
        return digest(formatted([DELAYED_PLAN, stage.PLAN]))
    return DELAYED_PLAN


def drawing_file(mode):
    if mode in PER_LAYOUT:
        return BASE / (mode + "-drawing.json")
    return LINE_DATA


def drawing(mode, fetch=False):
    """An independent stream sweep with no placement or KLayout input."""
    drawing_plan(mode)
    raw = package(mode, fetch)[0][GDS]
    metal = sorted(stream.boxes(raw))
    pieces = list(strips.strips(metal))
    width, height = size(mode)
    require(
        metal
        and pieces
        and all(0 <= x < X <= width and 0 <= y < Y <= height for x, y, X, Y in pieces),
        "outside block",
    )
    return {
        "design": mode,
        "gds": digest(raw),
        "width_nm": width,
        "height_nm": height,
        "raw": len(metal),
        "pieces": len(pieces),
        "geometry": digest(formatted(metal)),
        "union": digest(formatted(pieces)),
        "drawn_nm2": sum(map(place.square_area, pieces)),
        "physical": False,
        "approved": False,
    }


def check_repeated(mode, fetch=False, record=False):
    require(mode in PER_LAYOUT, "unknown repeated layout")
    table = {mode: drawing(mode, fetch)}
    path = drawing_file(mode)
    if record and not path.exists():
        with path.open("xb") as f:
            f.write(formatted(table))
    require(formatted(table) == path.read_bytes(), "different repeated drawing")
    return table[mode]


def check_lines(fetch=False, record=False):
    table = {m: drawing(m, fetch) for m in PREVIOUS}
    if record:
        with LINE_DATA.open("xb") as stream:
            stream.write(formatted(table))
    require(formatted(table) == LINE_DATA.read_bytes(), "changed metal drawings")
    for m, b in table.items():
        print(
            m,
            b["raw"],
            round(100 * b["drawn_nm2"] / (b["width_nm"] * b["height_nm"]), 4),
            flush=True,
        )


def verify(fetch=False, record=False, matched=False, single=False):
    require(not (single and matched), "choose one study")
    modes = SINGLE if single else MATCHED if matched else MODES
    output = table(modes[0])
    compute.BUILD.mkdir(exist_ok=True, parents=True)
    holder = Path(tempfile.mkdtemp(dir=compute.BUILD, prefix="bound-"))
    records = {k: evaluate(k, holder, fetch) for k in modes}
    if record:
        with output.open("xb") as f:
            f.write(formatted(records))
    require(formatted(records) == output.read_bytes(), "changed bounds")
    return records


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--matched", action="store_true")
    p.add_argument("--single", action="store_true")
    a = p.parse_args()
    verify(a.fetch, a.record, a.matched, a.single)
