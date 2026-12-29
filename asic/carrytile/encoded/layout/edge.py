"""Separate boundary experiment on the two failed F fill proposals."""

import argparse
import json
import subprocess
import tempfile
from itertools import product
from pathlib import Path

from manufacturing.density import combine, place, stream
from manufacturing.extraction import macro
from manufacturing.panels import diagnostic
from manufacturing.panels.perimeter import propose
from manufacturing.panels.tile_edge import clearance
from manufacturing.records import digest, formatted, require

from ...bypass.design import write
from . import device, process, stage, survey

PLAN = stage.HERE / "edge-plan.md"
OUT = stage.HERE / "edges"
MODES = ("carryfliptile-f8", "carryfliptile-f32")
SEEDS = (420, 210, 105)
TESTS = range(420, 104, -5)
W, H = 202080, 154980
TARGET = 10_961_425_440


def inputs(mode):
    require(mode in MODES, "outside the two failures")
    doc, selection = device.headers(mode)
    survey.audit(mode, doc, selection)
    _, files = process.project(mode)
    gds = files[process.GDS]
    wires = sorted(stream.boxes(gds))
    original = selection["original"]
    shapes = sorted(map(tuple, selection["levels"]["M2"]))
    drawn = original["metals_nm2"]["M2"]
    require(
        (W, H, TARGET) == (propose.W, propose.H, propose.TARGET)
        and TARGET * 100 == W * H * 35
        and digest(gds) == doc["streams"]["bare"]
        and digest(formatted(wires)) == original["geometry_sha256"]
        and drawn + combine.measure(shapes)
        == selection["copy"]["layers"]["M2"]["total_nm2"]
        < TARGET,
        "starting geometry",
    )
    combine.verify(shapes, wires, W, H)
    return selection, gds, wires, shapes, drawn


def check_grid(boxes, wires, edge):
    require(
        edge in TESTS
        and all(
            len(row) == 4
            and all(type(x) is int for x in row)
            and min(row[0], row[1], W - row[2], H - row[3]) >= edge
            for row in boxes
        )
        and boxes
        and boxes == sorted(boxes),
        "perimeter",
    )
    # Only the distance to the outline can change. Every wire and other
    # island still requires 420 nm, including diagonal distances.
    combine.verify(boxes, wires, W, H, setback=105)


def sweep(exe, metal, shapes, drawn):
    return {str(e): propose.line(exe, shapes, metal, drawn, e) for e in SEEDS}


def endpoint(result, edge, wires, shapes, drawn):
    final = [tuple(x) for x in result["rectangles"]]
    check_grid(final, wires, edge)
    n, area = len(shapes), combine.measure(shapes)
    require(len(result["passes"]) == 8, "sweep count")
    for j, row in enumerate(result["passes"]):
        epoch, axis, edits, count, next_area, total = row
        require(
            all(type(x) is int for x in row)
            and divmod(j, 2) == (epoch, axis)
            and next_area + drawn == total
            and count > 0
            and (
                (next_area > area and edits > 0)
                or (next_area == area and edits == 0 and count == n)
            ),
            "sweep progress",
        )
        n, area = count, next_area
    require(n == len(final) and combine.measure(final) == area, "terminal area")
    return final


def search(sweeps, wires, shapes, drawn):
    """Keep the first passing margin, continue reporting through 105 nm."""
    require(set(sweeps) == {str(e) for e in SEEDS}, "missing seed")
    proposals = [endpoint(sweeps[str(e)], e, wires, shapes, drawn) for e in SEEDS]
    rows = []
    chosen = None
    current = shapes
    for margin in TESTS:
        gains = []
        for pool in proposals:
            clipped = propose.clip(pool, margin)
            joined = combine.merge(current, clipped)
            gain = combine.measure(joined) - combine.measure(current)
            require(gain >= 0, "cut loss")
            if gain:
                current = joined
            gains.append(gain)
        check_grid(current, wires, margin)
        nm2 = drawn + combine.measure(current)
        row = {
            "edge_nm": margin,
            "total_nm2": nm2,
            "gains_nm2": gains,
            "count": len(current),
            "sha256": digest(formatted(current)),
        }
        rows.append(row)
        if chosen is None and (nm2 >= TARGET or margin == TESTS[-1]):
            chosen = (row, current)
    return rows, chosen


def rebuild(selection, gds, additions, edge):
    wire = sorted(stream.boxes(gds))
    boxes = sorted(map(tuple, additions))
    check_grid(boxes, wire, edge)
    levels = {**selection["levels"], "M2": [list(b) for b in boxes]}
    filled, insertion = place.insert(gds, levels)
    mark = {
        "original": digest(gds),
        "diagnostic": digest(filled),
        "insert": insertion,
        "layers": {
            k: {"rectangles_sha256": digest(formatted(sorted(s))), "count": len(s)}
            for k, s in levels.items()
        },
    }
    require(
        mark["original"] == selection["streams"]["bare"]
        and diagnostic.recover(gds, filled, mark) == levels,
        "non-additive or changed upper layers",
    )
    return macro.controls(mark, gds, filled)


def solve(mode, raw, solver=None):
    selection, gds, metal, start, drawn = inputs(mode)
    require(
        digest((propose.HERE / "strip.cpp").read_bytes()) == propose.CODE, "line source"
    )
    if solver is None:
        trial = json.loads(raw)
        scans = trial["sweeps"]
    else:
        scans = sweep(solver, metal, start, drawn)
    rows, (best, chosen) = search(scans, metal, start, drawn)
    streams = rebuild(selection, gds, chosen, best["edge_nm"])
    result = {
        "schema": "sv-f-metal2-edge-1",
        "mode": mode,
        "evidence": "geometry_only",
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "integrated": False,
        "prospective": False,
        "source_receipt": device.PINS[mode],
        "starting_fill": selection["streams"]["filler"],
        "solver": propose.CODE,
        "plan": digest(PLAN.read_bytes()),
        "target_nm2": TARGET,
        "drawn_nm2": drawn,
        "start_nm2": drawn + combine.measure(start),
        "sweeps": scans,
        "trials": rows,
        "selected": best,
        "reached": best["total_nm2"] >= TARGET,
        "boxes": chosen,
        "streams": {k: digest(v) for k, v in streams.items()},
    }
    if raw is not None:
        require(formatted(result) == raw, "geometry replay differs")
    print(
        mode,
        "edge nm",
        best["edge_nm"],
        "margin nm2",
        best["total_nm2"] - TARGET,
        "HOLD",
        flush=True,
    )
    return result, clearance.rim(gds, chosen)


def consume(mode, folder=OUT):
    """Reconstruct exactly the previously selected study variant."""
    record = (folder / (mode + ".json")).read_bytes()
    data = json.loads(record)
    selection, gds, _, _, _ = inputs(mode)
    require(
        data["mode"] == mode
        and data["plan"] == digest(PLAN.read_bytes())
        and data["source_receipt"] == device.PINS[mode]
        and digest(formatted(data["boxes"])) == data["selected"]["sha256"]
        and data["decision"] == "HOLD"
        and data["approved"] is data["physical"] is False,
        "misbound geometry",
    )
    streams = rebuild(selection, gds, data["boxes"], data["selected"]["edge_nm"])
    require(
        {k: digest(v) for k, v in streams.items()} == data["streams"],
        "non-reproducible streams",
    )
    return data, streams


def neighbors(views):
    return boundary_pairs(views, stage.MODES, digest(PLAN.read_bytes()))


def boundary_pairs(views, modes, plan):
    require(set(views) == set(modes), "incomplete views")
    counts = {}
    conflicts = []
    for a, b in product(modes, repeat=2):
        failed = 0
        for offset, mirror in product(clearance.OFFSETS, clearance.MIRRORS):
            row = clearance.assess(views[a], views[b], offset, mirror)
            if row["count"]:
                conflicts.append(
                    {
                        "stationary": a,
                        "neighbor": b,
                        "offset": offset,
                        "mirrors": mirror,
                        "pairs": row["count"],
                        "extra_nm": row["extra_nm"],
                        "nearest": row["closest"],
                    }
                )
                failed += 1
        counts[a + "/" + b] = failed
    n = len(views) ** 2 * len(clearance.OFFSETS) * len(clearance.MIRRORS)
    require(n == 32 * len(modes) ** 2 and sum(counts.values()) == len(conflicts), "neighbor count")
    return {
        "schema": "sv-f-abutments-1" if len(modes) == 6 else "sv-direct-abutments-1",
        "evidence": "geometry_only",
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "integrated": False,
        "prospective": False,
        "plan": plan,
        "orientations": n,
        "conflicts": len(conflicts),
        "largest_extra_nm": max((x["extra_nm"] for x in conflicts), default=0),
        "counts": counts,
        "cases": conflicts,
    }


def run(folder, solver, create):
    outputs = {}
    views = {}
    for m in stage.MODES:
        if m in MODES:
            name = m + ".json"
            raw = None if create else (folder / name).read_bytes()
            item, views[m] = solve(m, raw, solver)
            outputs[name] = formatted(item)
        else:
            doc, sel = device.headers(m)
            survey.audit(m, doc, sel)
            _, original = process.project(m)
            views[m] = clearance.rim(original[process.GDS], sel["levels"]["M2"])
    census = neighbors(views)
    print(
        "Neighbor conflicts",
        census["conflicts"],
        "of",
        census["orientations"],
        "maximum added nm",
        census["largest_extra_nm"],
        flush=True,
    )
    census["inputs"] = {k: digest(v) for k, v in outputs.items()}
    census["first"] = device.PINS
    outputs["adjacent.json"] = formatted(census)
    if create:
        write(folder, outputs)
    require(
        all((folder / k).read_bytes() == v for k, v in outputs.items()),
        "changed neighbor report",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=OUT)
    parser.add_argument(
        "--out", type=Path, help="save all outcomes in a fresh directory"
    )
    parser.add_argument(
        "--solve", action="store_true", help="regenerate all sweeps with C++17"
    )
    args = parser.parse_args()
    if args.solve or args.out:
        with tempfile.TemporaryDirectory(prefix="sv-line-") as temp:
            exe = Path(temp) / "strip"
            subprocess.run(
                [
                    "c++",
                    "-std=c++17",
                    "-O3",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    str(propose.HERE / "strip.cpp"),
                    "-o",
                    str(exe),
                ],
                timeout=900,
                check=True,
            )
            run(args.out or args.folder, exe, args.out is not None)
    else:
        run(args.folder, None, False)


if __name__ == "__main__":
    main()
