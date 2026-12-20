"""Conditional inter-block gap test for the registered Metal2 placements."""

import argparse
import json
from collections import Counter
from itertools import combinations, pairwise, product
from pathlib import Path

from asic.carryjoint.trials import put
from characterization.shuttle27.expanded import layout
from manufacturing.density import stream
from manufacturing.panels import edges
from manufacturing.records import digest, formatted, require

from . import geometry as geo

DISTANCE = 420
GRID = 5
TYPES = (("fill", "fill"), ("fill", "wire"), ("wire", "fill"))
OFFSETS = tuple(v for v in product((-1, 0, 1), repeat=2) if any(v))
MIRRORS = tuple(product((False, True), repeat=2))


def translated(box, offset, d):
    x, y = offset
    return tuple(v + delta * d for v, delta in zip(box, (x, y, x, y), strict=True))


def minimum_move(a, b, offset):
    """Move an outward-facing neighbor until clearance reaches 420 nm."""
    require(offset in OFFSETS, "invalid offset")
    for nm in range(0, DISTANCE + 1, GRID):
        if edges.gap(a, translated(b, offset, nm)) >= DISTANCE**2:
            return nm
    raise ValueError("outside aligned bounds")


def outlines():
    """Read the recorded drawn outlines, independent of present allocation."""
    d = layout.ROOT
    assembly = (d / "evidence/assembly.json").read_bytes()
    raw = (d / "map.csv").read_bytes()
    require(
        digest(assembly)
        == "921af62c809eeef620113ca31168033606eae8e7174608ad45e0b7b59d5ee3a4"
        and digest(raw)
        == "36d6e34d1faef79726515b7db875ae236efaee8fefd6f932d4896d4b465aa812",
        "changed scenario",
    )
    doc = json.loads(assembly)
    require(
        doc["assigned"] is doc["physical"] is doc["approved"] is False
        and doc["decision"] == "HOLD",
        "unrecognized scenario",
    )
    # Six of the 526 outlines cover multiple grid positions. Decode those
    # with the pinned carrier reader, including the reversal of row order.
    _, grid = layout.read()
    xs, ys = layout.X, layout.Y
    outlines_nm = []
    for line in raw.decode().splitlines()[1:]:
        x, y, w, h = map(int, line.split(",")[:4])
        outlines_nm.append((x, y, x + w, y + h))
    require(len(outlines_nm) == 526 and len(grid) == 560, "incomplete grid")
    actual_min = min(edges.gap(a, b) for a, b in combinations(outlines_nm, 2))
    require(actual_min > 0, "overlapping outlines")
    gaps = {}
    for side, positions, size in (("x", xs, geo.W), ("y", ys, geo.H)):
        steps = [y - x - size for x, y in pairwise(positions)]
        require(min(steps) > 0, "overlapping macro outlines")
        gaps[side] = {str(k): n for k, n in sorted(Counter(steps).items())}
    cases = {}
    occupied = set()
    for row in doc["cases"]:
        size = row["side"]
        points = [
            p
            for p in sorted(layout.GRID)
            if layout.selector(p)[0] not in layout.INACTIVE
            and layout.address(p) == row["address"]
        ]
        require(size in (1, 2) and len(points) == 1, "ambiguous address")
        sites = layout.footprint(points[0], f"{size}x{size}")
        require(
            not (sites & occupied) and all(grid[p] == "F" for p in sites),
            "occupied or unavailable site",
        )
        occupied |= sites
        physical = {(i, len(ys) - 1 - j) for i, j in sites}
        x, y = min(physical)
        right, top = max(physical)
        box = (xs[x], ys[y], xs[right] + geo.W, ys[top] + geo.H)
        require(
            (box[2] - box[0], box[3] - box[1])
            == ((geo.W, geo.H) if size == 1 else (419520, 313740)),
            "wrong physical extent",
        )
        cases[row["name"]] = box
    require(
        len(cases) == 8 and set(geo.CASES) <= cases.keys() and len(occupied) == 14,
        "missing assignment",
    )
    distances = []
    for a, b in combinations(cases, 2):
        u, v = cases[a], cases[b]
        dx = max(0, u[0] - v[2], v[0] - u[2])
        dy = max(0, u[1] - v[3], v[1] - u[3])
        require(
            edges.gap(u, v) == dx * dx + dy * dy, "inconsistent axis and Euclidean gaps"
        )
        distances.append([a, b, dx, dy, dx * dx + dy * dy])
    return {
        "outline_count": len(outlines_nm),
        "all_outlines_minimum_nm2": actual_min,
        "map_sha256": digest(raw),
        "assembly_sha256": digest(assembly),
        "axis_gaps_nm": gaps,
        "boxes_nm": cases,
        "pairs": distances,
        "minimum_nm2": min(t[-1] for t in distances),
        "assigned": False,
    }


def rim(raw, fill):
    require(
        (edges.W, edges.H, edges.MARGIN) == (geo.W, geo.H, DISTANCE), "wrong boundary"
    )
    data = {"wire": sorted(set(stream.boxes(raw))), "fill": sorted(map(tuple, fill))}
    for layer in data.values():
        require(
            layer
            and all(
                0 <= x < u <= geo.W and 0 <= y < v <= geo.H for x, y, u, v in layer
            ),
            "out-of-bounds shape",
        )
    return {k: [r for r in v if edges.rim(r)] for k, v in data.items()}


def assess(left, right, offset, flip):
    neighbor = {
        label: [edges.transform(box, *offset, *flip) for box in boxes]
        for label, boxes in right.items()
    }
    violations = []
    nearest = None
    for p, q in TYPES:
        for a, b in product(left[p], neighbor[q]):
            d = edges.gap(a, b)
            if d < DISTANCE**2:
                move = minimum_move(a, b, offset)
                require(move > 0, "missing translation")
                row = [d, p, q, list(a), list(b), move]
                violations.append(row)
                if nearest is None or row < nearest:
                    nearest = row
    return {
        "count": len(violations),
        "closest": nearest,
        "extra_nm": max((v[-1] for v in violations), default=0),
        "violations": sorted(violations),
    }


def enumerate_cases(views):
    require(set(views) == set(geo.CASES), "wrong neighbor set")
    count = 0
    bad = []
    pairs = {}
    for a, b in product(geo.CASES, repeat=2):
        failures = 0
        for offset, flip in product(OFFSETS, MIRRORS):
            count += 1
            row = assess(views[a], views[b], offset, flip)
            if row["count"]:
                bad.append(
                    {
                        "base": a,
                        "neighbor": b,
                        "offset": list(offset),
                        "reflection": list(flip),
                        **row,
                    }
                )
                failures += 1
        pairs[a + "/" + b] = failures
    require(
        count == 1152 and sum(pairs.values()) == len(bad),
        "incomplete reflection census",
    )
    return {
        "orientations": count,
        "failures": len(bad),
        "failed_by_pair": pairs,
        "violating_gaps": sum(r["count"] for r in bad),
        "largest_move_nm": max((r["extra_nm"] for r in bad), default=0),
        "witnesses": bad,
    }


def study(folder=geo.RESULTS, fetch=False, initial_only=False):
    views = {}
    hashes = {}
    for m in geo.CASES:
        base = geo.original(m, fetch)
        layers, streams = base[-2:]
        views[m] = rim(streams["bare"], layers["M2"])
        hashes[m] = digest(streams["filler"])
        if m == geo.SPECIAL:
            chosen = base
    report = {
        "schema": "sv-tile-edge-test-1",
        "plan": geo.PLAN,
        "conditional_geometry": True,
        "physical": False,
        "integrated": False,
        "approved": False,
        "decision": "HOLD",
        "clearance_nm": DISTANCE,
        "translation_grid_nm": GRID,
        "cells": hashes,
        "outlines": outlines(),
        "prior": enumerate_cases(views),
    }
    if not initial_only:
        data, layers, streams = geo.replay(chosen, folder)
        views[geo.SPECIAL] = rim(streams["bare"], layers["M2"])
        report.update(
            selected=enumerate_cases(views),
            selected_setback_nm=data["selected_nm"],
            selected_gds=digest(streams["filler"]),
        )
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--folder", type=Path, default=geo.RESULTS)
    cli.add_argument("--initial-only", action="store_true")
    cli.add_argument("--record", action="store_true")
    a = cli.parse_args()
    result = study(a.folder, a.fetch, a.initial_only)
    if not a.initial_only:
        put(a.folder / "clearance.json", formatted(result), a.record)
    for key in ("prior", "selected"):
        if key in result:
            row = result[key]
            print(
                key,
                row["orientations"],
                row["failures"],
                row["violating_gaps"],
                row["largest_move_nm"],
            )
    print("Outline gaps nm", result["outlines"]["axis_gaps_nm"])
