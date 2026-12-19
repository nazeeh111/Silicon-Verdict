"""Continuous-window inputs from the original, unmodified public OAS files."""

import argparse
import json
import sys

from manufacturing.records import digest, formatted, require

from . import inputs as src
from . import observe

PITCH = 10000
LOCK = {
    "27a": "01b40bdb8a18bc9865e3b664aeb17eb330d5a3fd44549e491fdd21f97368a1d6",
    "26b": "1ed4566f240d4117662d7195cc617f87b41bd62df8b8c603dd8817ccdff879e1",
}


def chunk(db, ly, top, box, pitch=PITCH):
    x, y, u, v = box
    region = db.Box(*box)
    boundary = db.Region(region)
    nx, ny = (u - x) // pitch, (v - y) // pitch
    require(nx * pitch == u - x and ny * pitch == v - y, "inexact subdivision")
    irregular = []

    def part(purpose):
        overlap = db.Region(
            top.begin_shapes_rec_overlapping(ly.layer(10, purpose), region)
        )
        overlap.merged_semantics = False
        irregular.append(overlap.non_rectilinear().count())
        overlap.merged_semantics = True
        return overlap & boundary

    draw, fill, slit = map(part, (0, 22, 24))
    material = ((draw + fill) - slit).merged()
    irregular.append(material.non_rectilinear().count())
    image = material.rasterize(db.Point(x, y), db.Vector(pitch, pitch), nx, ny)
    require(
        len(image) == ny and all(len(row) == nx for row in image), "raster dimensions"
    )
    cells = []
    disagreements = 0
    residual = 0
    for j, row in enumerate(image):
        bottom = y + j * pitch
        strip = material & db.Region(db.Box(x, bottom, u, bottom + pitch))
        values = []
        for k, value in enumerate(row):
            left = x + k * pitch
            pixel = db.Region(db.Box(left, bottom, left + pitch, bottom + pitch))
            count = (strip & pixel).area()
            require(0 <= count <= pitch * pitch, "pixel area")
            values.append(count)
            disagreements += int(round(value) != count)
            residual = max(residual, abs(value - count))
        cells.append(values)
    recount = sum(map(sum, cells))
    return cells, {
        "non_orthogonal": irregular,
        "mismatches": disagreements,
        "max_residual_micro_nm2": round(1e6 * residual),
        "area": material.area(),
        "difference": recount - material.area(),
    }


def read(role):
    from klayout import db

    source, head = src.load(role)
    path = src.WORK / (role + "-fine.oas")
    src.cache(path, source)
    coarse = (src.HOME / "records" / role / (role + ".json")).read_bytes()
    require(digest(coarse) == LOCK[role], "coarse source record changed")
    report = json.loads(coarse)
    require(formatted(report["source"]) == formatted(head), "source identity")
    record = report["measurements"]
    ly = db.Layout()
    ly.read(str(path))
    top = ly.top_cell()
    require(
        ly.dbu == 0.001
        and record["top"] == top.name
        and observe.extent(ly, top, db) == record["boundaries"],
        "different geometry",
    )
    w, h = observe.TARGET[role]
    nx, ny = w // PITCH, h // PITCH
    matrix = [[None] * nx for _ in range(ny)]
    stats = []
    for index, (box, values) in enumerate(record["tiles"]):
        block, counts = chunk(db, ly, top, box)
        require(values[-1] == counts["area"], "tile subtotal differs")
        start = box[0] // PITCH
        for j, row in enumerate(block):
            dest = matrix[box[1] // PITCH + j]
            require(all(n is None for n in dest[start : start + len(row)]), "overlap")
            dest[start : start + len(row)] = row
        stats.append(counts)
        if index % 20 == 0:
            print(role, index, counts, flush=True)
    require(
        len(matrix) == ny and all(len(z) == nx and None not in z for z in matrix),
        "incomplete grid",
    )
    exact = all(
        not any(row["non_orthogonal"])
        and not row["mismatches"]
        and not row["difference"]
        for row in stats
    )
    print(
        "::notice title=Pixel test::",
        role,
        exact,
        "nonrectilinear blocks",
        sum(any(n["non_orthogonal"]) for n in stats),
        "pixel mismatches",
        sum(n["mismatches"] for n in stats),
        "total",
        sum(map(sum, matrix)),
        flush=True,
    )
    return {
        "schema": "sv-27a-density-grid-1",
        "role": role,
        "physical": False,
        "approved": False,
        "project_present": False,
        "source": head,
        "coarse": LOCK[role],
        "cells_nm2": matrix,
        "pitch_nm": PITCH,
        "statistics": stats,
        "exact": exact,
        "plan": digest((src.HOME / "continuous.md").read_bytes()),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("role", choices=src.OPTIONS)
    args = p.parse_args()
    try:
        blob = formatted(read(args.role))
        src.OUT.mkdir(exist_ok=True, parents=True)
        src.cache(src.OUT / (args.role + "-map.json"), blob)
        print("::notice title=Map coverage::", len(blob), digest(blob), flush=True)
    except Exception as exc:
        print(
            "::error title=Window grid::" + str(exc).replace("\n", " ")[:360],
            file=sys.stderr,
        )
        raise
