"""Bound 27a without assigning fractions to any diagonal pixel."""

import json
import sys

from manufacturing.records import digest, formatted, require

from . import grid, observe
from . import inputs as src


def loop(values):
    pts = [(p.x, p.y) for p in values]
    require(len(pts) >= 3, "short ring")
    return abs(
        sum(
            x * v - y * u for (x, y), (u, v) in zip(pts, pts[1:] + pts[:1], strict=True)
        )
    ), pts


def charge(poly):
    total, hull = loop(poly.each_point_hull())
    holes = []
    for j in range(poly.holes()):
        hole, ring = loop(poly.each_point_hole(j))
        total -= hole
        holes.append(ring)
    box = observe.box(poly.bbox())
    require(
        0 < total <= 2 * observe.area(box) and abs(total - 2 * poly.area()) <= 1,
        "nonrectangular area",
    )
    return digest(formatted([hull, holes])), [box, total]


def extract(db, ly, top, q, charges):
    frame = db.Box(*q)
    masks = []
    seen = []
    for purpose in (0, 22, 24):
        source = db.Region(
            top.begin_shapes_rec_overlapping(ly.layer(10, purpose), frame)
        )
        source.merged_semantics = False
        if purpose == 24:
            require(source.is_empty(), "slit control failed")
            continue
        regular = source.rectilinear()
        odd = source.non_rectilinear()
        regular.merged_semantics = False
        odd.merged_semantics = False
        require(
            regular.count() + odd.count() == source.count(),
            "non-exhaustive polygon split",
        )
        seen.append([regular.count(), odd.count()])
        for shape in odd.each():
            key, record = charge(shape)
            require(charges.setdefault(key, record) == record, "charge drift")
        masks.append(regular & db.Region(frame))
    result = (masks[0] + masks[1]).merged()
    require(result.non_rectilinear().is_empty(), "sloped material left")
    return result, seen


def pixels(db, q, material, step):
    left, bottom, right, top = q
    n, m = (right - left) // step, (top - bottom) // step
    require(n * step == right - left and m * step == top - bottom, "unaligned bounds")
    image = material.rasterize(db.Point(left, bottom), db.Vector(step, step), n, m)
    require(len(image) == m and all(len(row) == n for row in image), "shape")
    result = []
    for j, row in enumerate(image):
        y = bottom + j * step
        strip = material & db.Region(db.Box(left, y, right, y + step))
        integers = []
        for k, value in enumerate(row):
            x = left + k * step
            count = (strip & db.Region(db.Box(x, y, x + step, y + step))).area()
            require(0 <= count <= step**2 and count == value, "cell discrepancy")
            integers.append(count)
        result.append(integers)
    require(sum(map(sum, result)) == material.area(), "partition discrepancy")
    return result


def control(db):
    ly = db.Layout()
    top = ly.create_cell("control")
    top.shapes(ly.layer(10, 0)).insert(db.Box(0, 0, 17, 20))
    top.shapes(ly.layer(10, 22)).insert(db.Box(10, 5, 20, 15))
    top.shapes(ly.layer(10, 0)).insert(
        db.Polygon([db.Point(5, 5), db.Point(25, 25), db.Point(25, 5)])
    )
    charges = {}
    region, counts = extract(db, ly, top, [0, 0, 30, 30], charges)
    require(
        sum(map(sum, pixels(db, [0, 0, 30, 30], region, 10))) == 370
        and counts == [[1, 1], [1, 0]]
        and [k[1] for k in charges.values()] == [400],
        "triangle or overlap",
    )
    top.shapes(ly.layer(10, 24)).insert(db.Box(2, 2, 7, 7))
    try:
        extract(db, ly, top, [0, 0, 30, 30], {})
    except ValueError as error:
        require("slit" in str(error), "unrelated control failure")
    else:
        raise ValueError("missed slit")


def read():
    from klayout import db

    control(db)
    raw, source = src.load("27a")
    loc = src.WORK / "bound.oas"
    src.cache(loc, raw)
    base = (src.HOME / "records/27a/27a.json").read_bytes()
    require(digest(base) == grid.LOCK["27a"], "missing reference")
    old = json.loads(base)
    require(source == old["source"], "wrong layout")
    ly = db.Layout()
    ly.read(str(loc))
    top = ly.top_cell()
    obs = old["measurements"]
    require(
        top.name == obs["top"]
        and ly.dbu == 0.001
        and observe.extent(ly, top, db) == obs["boundaries"],
        "extent changed",
    )
    pitch = grid.PITCH
    rows = [[None] * 447 for _ in range(570)]
    charges = {}
    stats = []
    for n, (q, old_counts) in enumerate(obs["tiles"]):
        block, tally = extract(db, ly, top, q, charges)
        values = pixels(db, q, block, pitch)
        x, y = q[0] // pitch, q[1] // pitch
        for j, line in enumerate(values):
            require(
                all(v is None for v in rows[y + j][x : x + len(line)]),
                "duplicate origin",
            )
            rows[y + j][x : x + len(line)] = line
        stats.append([tally, block.area(), old_counts[-1]])
        if n % 20 == 0:
            print(n, stats[-1], len(charges), flush=True)
    require(all(len(r) == 447 and None not in r for r in rows), "lost pixels")
    area2 = sum(a for _, a in charges.values())
    known = sum(map(sum, rows))
    print(
        "::notice title=Metal area bracket::",
        known,
        area2,
        len(charges),
        obs["totals_nm2"][-1],
        flush=True,
    )
    return {
        "schema": "sv-27a-envelope-1",
        "role": "27a",
        "physical": False,
        "approved": False,
        "project_present": False,
        "source": source,
        "plan": digest((src.HOME / "enclosure.md").read_bytes()),
        "pitch_nm": pitch,
        "coarse": grid.LOCK["27a"],
        "cells_nm2": rows,
        "area2": area2,
        "omitted": charges,
        "statistics": stats,
    }


if __name__ == "__main__":
    try:
        output = formatted(read())
        src.OUT.mkdir(exist_ok=True, parents=True)
        src.cache(src.OUT / "enclosure.json", output)
        print("::notice title=Enclosure report::", digest(output))
    except Exception as e:
        print(
            "::error title=Enclosure check::" + str(e).replace("\n", " ")[:360],
            file=sys.stderr,
        )
        raise
