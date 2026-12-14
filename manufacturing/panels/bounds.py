"""Independent integer measurements of unmodified two-tile layouts."""

import argparse
import json
import tempfile
from pathlib import Path

from manufacturing.density import compute, place, stream, strips
from manufacturing.devices.sources import GDS
from manufacturing.records import digest, formatted, require, tree

BASE = Path(__file__).resolve().parent
MODES = ("base", "exchange", "mask")
SIZE = (202080, 313740)
AREAS = BASE / "bounds.json"


def locations(mode):
    require(mode in MODES, "design")
    base = compute.ROOT / "asic" / ("product" if mode == "mask" else "deployment")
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
        and report["tiles"] == "1x2"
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
    width, height = SIZE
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


def verify(fetch=False, record=False):
    compute.BUILD.mkdir(exist_ok=True, parents=True)
    holder = Path(tempfile.mkdtemp(dir=compute.BUILD, prefix="bound-"))
    records = {k: evaluate(k, holder, fetch) for k in MODES}
    if record:
        with AREAS.open("xb") as f:
            f.write(formatted(records))
    require(formatted(records) == AREAS.read_bytes(), "changed bounds")
    return records


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    verify(a.fetch, a.record)
