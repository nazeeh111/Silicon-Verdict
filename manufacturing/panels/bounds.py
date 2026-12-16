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
SIZE = (202080, 313740)
AREAS = BASE / "bounds.json"


def size(mode):
    require(mode in GEOMETRIES, "unknown block")
    return (202080, 154980) if mode in SINGLE else SIZE


def table(mode):
    require(mode in GEOMETRIES, "design")
    if mode in SINGLE:
        return BASE / "single.json"
    return BASE / "matched.json" if mode in MATCHED else AREAS


def locations(mode):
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
