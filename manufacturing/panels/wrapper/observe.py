"""Stream Metal2 unions from a released or in-progress public carrier, read only."""

import argparse
import sys
from collections import Counter

from manufacturing.panels.carrier import inputs as grid
from manufacturing.records import digest, formatted, require

from . import inputs as src

TARGET = {"26b": (3600000, 5000000), "27a": (4470000, 5700000)}
STEP = 400000
NAMES = ("drawing", "filler", "slit", "drawing_after_slits", "metal")


def box(b):
    return [b.left, b.bottom, b.right, b.top]


def area(b):
    return (b[2] - b[0]) * (b[3] - b[1])


def partition(b):
    x, y, r, t = b
    for l in range(x, r, STEP):
        for z in range(y, t, STEP):
            yield [l, z, min(l + STEP, r), min(z + STEP, t)]


def extent(ly, top, db):
    info = []
    for a, k in ((189, 0), (39, 4)):
        boundary = db.Region(top.begin_shapes_rec(ly.layer(a, k)))
        if not boundary.is_empty():
            info.append(
                {
                    "purpose": f"{a}/{k}",
                    "box": box(boundary.bbox()),
                    "nm2": boundary.area(),
                    "count": boundary.count(),
                }
            )
    b = box(top.bbox())
    info.append({"purpose": "extent", "box": b, "nm2": area(b), "count": 1})
    return info


def shapes(ly, top, db, region):
    cut = db.Box(*region)
    clip = db.Region(cut)

    def material(p):
        return db.Region(top.begin_shapes_rec_overlapping(ly.layer(10, p), cut)) & clip

    draw = material(0)
    fill = material(22)
    slit = material(24)
    return [
        draw.area(),
        fill.area(),
        slit.area(),
        (draw - slit).area(),
        ((draw + fill) - slit).area(),
    ]


def positions(role):
    out = {}
    if role == "27a":
        for key, (x, y, _) in grid.positions().items():
            out[key] = [x, y, x + grid.W, y + grid.H]
    return out


def read_cells(top, domain):
    # Only top-level user cell boxes of the exact target size enter this group.
    counts = Counter()
    targets = []
    for inst in top.each_inst():
        name = inst.cell.name
        if not name.startswith("tt_um_"):
            continue
        b = box(inst.bbox())
        w, h = b[2] - b[0], b[3] - b[1]
        counts[str(w) + "x" + str(h)] += 1
        if (
            (w, h) == (grid.W, grid.H)
            and b[0] >= domain[0]
            and b[1] >= domain[1]
            and b[2] <= domain[2]
            and b[3] <= domain[3]
        ):
            targets.append(b)
    return dict(counts), sorted(targets)


def evaluate(role, layout):
    from klayout import db

    ly = db.Layout()
    ly.read(str(layout))
    top = ly.top_cell()
    require(top is not None and ly.dbu == 0.001, "hierarchy or units")
    boundaries = extent(ly, top, db)
    print(
        "::notice title=Physical dimensions::",
        role,
        top.name,
        ly.cells(),
        boundaries,
        flush=True,
    )
    w, h = TARGET[role]
    die = [0, 0, w, h]
    counts, user = read_cells(top, die)
    print(
        "::notice title=User instances::",
        role,
        sum(counts.values()),
        len(user),
        sorted(counts.items(), key=lambda r: -r[1])[:8],
        flush=True,
    )

    def measure(q):
        v = shapes(ly, top, db, q)
        require(
            all(0 <= x <= area(q) for x in v) and v[3] <= v[4] <= v[0] + v[1],
            "invalid material union",
        )
        return [q, v]

    tiles = [measure(q) for q in partition(die)]
    totals = [sum(t[1][j] for t in tiles) for j in range(len(NAMES))]
    require(totals[0] > 0 and totals[1] > 0 and totals[-1] > 0, "no material")
    print("::notice title=Whole rectangle::", role, totals, area(die), flush=True)
    # Remeasure each complete 800 um window from the original shapes.
    windows = []
    for q, _ in tiles:
        x, y = q[:2]
        if x + 2 * STEP <= w and y + 2 * STEP <= h:
            windows.append(measure([x, y, x + 2 * STEP, y + 2 * STEP]))
    slots = {k: measure(q) for k, q in positions(role).items()}
    seen = {tuple(q): v for q, v in slots.values()}
    users = [[q, seen[tuple(q)]] if tuple(q) in seen else measure(q) for q in user]
    return {
        "top": top.name,
        "dbu_nm": 1,
        "cells": ly.cells(),
        "boundaries": boundaries,
        "nominal": die,
        "members": counts,
        "columns": list(NAMES),
        "tiles": tiles,
        "totals_nm2": totals,
        "windows": windows,
        "coordinates": slots,
        "macros": users,
    }


def report(role):
    raw, source = src.load(role)
    name = src.WORK / (role + ".oas")
    src.cache(name, raw)
    require(digest(name.read_bytes()) == source["sha256"], "changed layout")
    values = evaluate(role, name)
    return {
        "schema": "sv-public-wrapper-areas-1",
        "source": source,
        "role": role,
        "physical": False,
        "approved": False,
        "project_present": False,
        "evidence": "external_layout",
        "measurements": values,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("role", choices=src.OPTIONS)
    args = p.parse_args()
    try:
        result = report(args.role)
        data = formatted(result)
        src.OUT.mkdir(exist_ok=True, parents=True)
        src.cache(src.OUT / (args.role + ".json"), data)
        print(
            "::notice title=Wrapper measurements::", args.role, digest(data), flush=True
        )
    except Exception as exc:
        print(
            "::error title=Geometry reader::" + str(exc).replace("\n", " ")[:360],
            file=sys.stderr,
        )
        raise
