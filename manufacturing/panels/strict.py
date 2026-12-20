"""Recombine the two original 25 nm raster scans at strictly unchanged clearances."""

import json
from types import SimpleNamespace

from manufacturing.density import combine, place, stream, strips
from manufacturing.records import digest, formatted, require

from . import bounds


def eligible(mode):
    require(
        mode in bounds.PER_LAYOUT and place.VIEWS["strict"] == (2000, 5000, 25, 425, 600),
        "different strict rules",
    )


def verify(boxes, metal, w, h):
    require(
        boxes
        and all(
            all(type(point) is int and point % 25 == 0 for point in (x, y, u, v))
            and x >= 425
            and y >= 425
            and u <= w - 425
            and v <= h - 425
            and 2000 <= u - x <= 5000
            and 2000 <= v - y <= 5000
            for x, y, u, v in boxes
        ),
        "strict geometry",
    )
    require(
        all(i == j for i, j in combine.edges(boxes, boxes, square_gap=600)),
        "strict fill gap",
    )
    require(
        next(combine.edges(boxes, metal, square_gap=425), None) is None,
        "strict signal halo",
    )


def select(mode, raw, exe):
    eligible(mode)
    rect = list(strips.strips(sorted(stream.boxes(raw))))
    drawing = bounds.drawing_file(mode)
    baseline = json.loads(drawing.read_bytes())[mode]
    require(
        digest(raw) == baseline["gds"] and digest(formatted(rect)) == baseline["union"],
        "different metal",
    )
    area = combine.measure(rect)
    width, height = bounds.size(mode)
    require(area == baseline["drawn_nm2"], "wrong area")
    box = SimpleNamespace(right=width, top=height)
    trials = [place.trial(exe, box, rect, area, "strict", axis) for axis in (0, 1)]
    for _, candidate in trials:
        verify(candidate, rect, width, height)
    merged = combine.merge(trials[0][1], trials[1][1], square_gap=600)
    verify(merged, rect, width, height)
    target = (width * height * 37 + 99) // 100
    selected = sorted(place.balance(merged, target - area))
    total = area + combine.measure(selected)
    require(total <= width * height * 60 // 100, "upper coverage")
    return selected, {
        "policy": "strict",
        "axis": "joint",
        "count": len(selected),
        "total_nm2": total,
        "unthinned_nm2": {"strict": [t[0] for t in trials]},
        "merged_nm2": area + combine.measure(merged),
        "grid_nm": 25,
        "rectangles_sha256": digest(formatted(selected)),
    }


def geometry(mode, report, groups, raw, *, reflections=False):
    """Check against the first two strict scans and the exact baseline stream."""
    eligible(mode)
    first = bounds.BASE / mode
    from . import diagnostic

    key = (first / "manifest.json").read_bytes()
    require(digest(key) == diagnostic.PINS[mode], "unverified first run")
    blob = (first / "density.json").read_bytes()
    require(
        digest(blob) == json.loads(key)["files"]["audit/density.json"],
        "changed first fill",
    )
    base = json.loads(blob)
    layer = report["copy"]["layers"]
    original = base["copy"]["layers"]
    for name, facts in layer.items():
        if name != "M2":
            require(facts == original[name], "non-target layer changed")
    info = layer["M2"]
    reference = original["M2"]["unthinned_nm2"]["strict"]
    require(
        report["gds"] == digest(raw) == base["gds"]
        and info["unthinned_nm2"] == {"strict": reference}
        and info["policy"] == "strict"
        and info["axis"] == ("reflections" if reflections else "joint")
        and info["grid_nm"] == 25
        and info["merged_nm2"] >= max(reference)
        and info["merged_nm2"] >= info["total_nm2"]
        and info["total_nm2"] <= report["bounds"]["strict"]["upper_nm2"],
        "changed scan or geometry",
    )
    verify(groups["M2"], sorted(stream.boxes(raw)), *bounds.size(mode))


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    from . import diagnostic

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=bounds.PER_LAYOUT)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--pdk", type=Path, required=True)
    args = parser.parse_args()
    diagnostic.build(args.mode, args.pdk.resolve(), args.fetch, strict_pair=True)
