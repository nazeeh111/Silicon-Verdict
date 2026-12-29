"""Recompute the one failed Metal2 proposal without modifying any original GDS."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from manufacturing.density import combine, stream
from manufacturing.panels.perimeter import propose
from manufacturing.panels.tile_edge import clearance
from manufacturing.records import digest, formatted, require

from ..bypass.design import write
from ..encoded.layout import edge
from . import process, process_reports, stage

MODE = "carryfliptile-b108"
PLAN = stage.HERE / "boundary.md"
OUT = stage.HERE / "boundary"
BATCH = process_reports.RUNS


def base(mode):
    require(
        process_reports.manifest(process_reports.ROOT)
        == process_reports.REVIEW.read_bytes(),
        "process archive binding",
    )
    doc, selection = process_reports.check(mode)
    _, files = process.project(mode)
    gds = files[process.GDS]
    require(
        digest(gds) == doc["streams"]["bare"]
        and doc["layouts"]["filler"]["drc"]["markers"] == int(mode == MODE),
        "different process result",
    )
    for row in doc["layouts"].values():
        require(
            {k: t["match"] for k, t in row["devices"].items()}
            == {"reference": True, "flipflop": False, "width": False},
            "LVS control",
        )
    if mode == MODE:
        require(
            set(doc["layouts"]["filler"]["drc"]["violations"]) == {"M2.j"},
            "different first marker",
        )
    return selection, gds, doc


def initial(selection, gds):
    metal = sorted(stream.boxes(gds))
    shapes = sorted(map(tuple, selection["levels"]["M2"]))
    drawn = selection["original"]["metals_nm2"]["M2"]
    require(
        digest(formatted(metal)) == selection["original"]["geometry_sha256"]
        and drawn + combine.measure(shapes)
        == selection["copy"]["layers"]["M2"]["total_nm2"]
        < edge.TARGET
        and edge.TARGET * 100 == edge.W * edge.H * 35
        and digest((propose.HERE / "strip.cpp").read_bytes()) == propose.CODE,
        "wrong target or starting point",
    )
    edge.check_grid(shapes, metal, 420)
    return metal, shapes, drawn


def solve(solver, previous):
    selection, gds, doc = base(MODE)
    metal, start, drawn = initial(selection, gds)
    scans = (
        edge.sweep(solver, metal, start, drawn)
        if solver
        else json.loads(previous)["sweeps"]
    )
    rows, (pick, boxes) = edge.search(scans, metal, start, drawn)
    streams = edge.rebuild(selection, gds, boxes, pick["edge_nm"])
    data = {
        "schema": "sv-direct-boundary-1",
        "mode": MODE,
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "measurements": 0,
        "prospective": False,
        "integrated": False,
        "evidence": "geometry_only",
        "protocol": digest(PLAN.read_bytes()),
        "solver": propose.CODE,
        "source": digest(process_reports.REVIEW.read_bytes()),
        "previous": doc["streams"],
        "sweeps": scans,
        "trials": rows,
        "selected": pick,
        "boxes": boxes,
        "initial_nm2": drawn + combine.measure(start),
        "target_nm2": edge.TARGET,
        "drawn_nm2": drawn,
        "reached": pick["total_nm2"] >= edge.TARGET,
        "streams": {k: digest(v) for k, v in streams.items()},
    }
    if previous is not None:
        require(previous == formatted(data), "changed selection")
    print(
        "Selected",
        pick["edge_nm"],
        "nm, margin",
        pick["total_nm2"] - edge.TARGET,
        "nm2",
        flush=True,
    )
    return formatted(data), clearance.rim(gds, boxes)


def consume(folder=OUT):
    selection, gds, doc = base(MODE)
    data = json.loads((folder / "proposal.json").read_bytes())
    chosen = data["selected"]
    require(
        data["protocol"] == digest(PLAN.read_bytes())
        and data["mode"] == MODE
        and data["previous"] == doc["streams"]
        and data["source"] == digest(process_reports.REVIEW.read_bytes())
        and data["decision"] == "HOLD"
        and data["approved"] is data["physical"] is False
        and digest(formatted(data["boxes"])) == chosen["sha256"]
        and data["drawn_nm2"] + combine.measure(data["boxes"]) == chosen["total_nm2"]
        and data["reached"] is (chosen["total_nm2"] >= edge.TARGET)
        and [t["edge_nm"] for t in data["trials"]] == list(edge.TESTS)
        and chosen
        == next(
            (v for v in data["trials"] if v["total_nm2"] >= edge.TARGET),
            data["trials"][-1],
        ),
        "wrong selection",
    )
    streams = edge.rebuild(selection, gds, data["boxes"], chosen["edge_nm"])
    require(
        data["streams"] == {k: digest(v) for k, v in streams.items()},
        "changed geometry",
    )
    return data, streams, doc


def run(folder, exe, create):
    old = None if create else (folder / "proposal.json").read_bytes()
    raw, ring = solve(exe, old)
    rings = {MODE: ring}
    for mode in BATCH:
        if mode == MODE:
            continue
        selection, gds, _ = base(mode)
        rings[mode] = clearance.rim(gds, selection["levels"]["M2"])
    census = edge.boundary_pairs(rings, tuple(BATCH), digest(PLAN.read_bytes()))
    require(census["orientations"] == 512, "adjacency count")
    census["selection"] = digest(raw)
    census["first"] = digest(process_reports.REVIEW.read_bytes())
    print(
        "Adjacent conflicts", census["conflicts"], "of", census["orientations"], "HOLD"
    )
    writes = {"proposal.json": raw, "neighbors.json": formatted(census)}
    if create:
        write(folder, writes)
    require(
        all((folder / k).read_bytes() == v for k, v in writes.items()),
        "different review bytes",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--folder", type=Path, default=OUT)
    cli.add_argument("--solve", action="store_true")
    args = cli.parse_args()
    if args.out or args.solve:
        with tempfile.TemporaryDirectory(prefix="sv-bnd-") as tmp:
            exe = Path(tmp) / "strip"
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
                check=True,
                timeout=900,
            )
            run(args.out or args.folder, exe, bool(args.out))
    else:
        run(args.folder, None, False)
