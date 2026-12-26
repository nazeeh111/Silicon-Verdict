"""Detached fill diagnostics for each of the matched placement experiments."""

import argparse
import subprocess
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from characterization.library import verify
from characterization.shuttle27 import process, technology
from manufacturing import dsp_pex
from manufacturing.density import combine, compute, place, refine, stream
from manufacturing.devices import run, schematic
from manufacturing.devices.sources import GATES, GDS, PNL, compare_logic
from manufacturing.extraction import macro, probe
from manufacturing.panels import extract
from manufacturing.panels.full_setback import inputs as I
from manufacturing.panels.full_setback import patches, series
from manufacturing.panels.perimeter import propose
from manufacturing.panels.tile_edge import transfer
from manufacturing.records import TOP, digest, formatted, require

from . import delivery, stage

W, H = I.WIDTH, I.HEIGHT
LIMIT = 35 * W * H // 100


def census(files, spice, cdl):
    """Use both delivered netlists and counts from the paired cell definitions."""
    cells = schematic.schematic_library(spice, cdl)
    n = compare_logic(files[PNL], files[GATES], cells)
    gates = schematic.netlist(files[PNL], cells)[0]
    counts = Counter()
    for cell, _ in gates.values():
        counts.update(cells[cell][1])
    require(len(gates) == n and len(counts) >= 2 and n > 142, "empty powered netlist")
    return {"inventory": {"instances": n, "devices_with_multiplicity": dict(counts)}}


def line(base, wires, shapes, drawn):
    exe = base / "line"
    subprocess.run(
        [
            "c++",
            "-O3",
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            propose.HERE / "strip.cpp",
            "-o",
            exe,
        ],
        check=True,
    )
    # The original perimeter study has a different outline. Pass this tile's
    # actual dimensions and drawn area to the same four-cycle solver.
    header, rest = I.encode(wires, shapes).split(b"\n", 1)
    p = subprocess.run(
        [exe, "edge", "84"],
        input=header + f" {drawn}\n".encode() + rest,
        capture_output=True,
        check=True,
        timeout=4200,
    )
    rows = [list(map(int, s.split())) for s in p.stderr.splitlines()]
    result = sorted(tuple(map(int, s.split())) for s in p.stdout.splitlines())
    combine.verify(result, wires, W, H)
    require(
        len(rows) == 8
        and all(
            len(r) == 6 and r[:2] == [i // 2, i % 2] and r[5] == drawn + r[4]
            for i, r in enumerate(rows)
        )
        and rows[-1][3:5] == [len(result), combine.measure(result)]
        and sorted([combine.measure(shapes), *(r[4] for r in rows)])
        == [combine.measure(shapes), *(r[4] for r in rows)],
        "line records",
    )
    return result, rows


def advance(start, wires, drawn, base):
    current = sorted(start)
    combine.verify(current, wires, W, H)
    log = {"start": series.key(current), "line": [], "patches": []}
    if drawn + combine.measure(current) < LIMIT:
        current, log["line"] = line(base, wires, current, drawn)
        log["after_line"] = series.key(current)
        print("Line", log["line"], flush=True)
    if drawn + combine.measure(current) < LIMIT:
        series.compile_tools(base, ["joint"])
        for spec in patches.MENU:
            text = subprocess.check_output(
                [base / "joint", *map(str, spec)],
                input=I.encode(wires, current),
                timeout=10800,
            )
            trial = series.parse(current, text)
            current = patches.proof(wires, current, trial, spec)
            log["patches"].append(trial)
            total = drawn + combine.measure(current)
            print("Cuts", spec, total, flush=True)
            if total >= LIMIT:
                break
    combine.verify(current, wires, W, H)
    return current, log


def placement(mode, original, base, *, pair=delivery):
    from klayout import db

    info, rect = compute.project("as_delivered", original, base)
    require(
        (info["width_nm"], info["height_nm"]) == (W, H) and LIMIT == I.TARGET,
        "unexpected area",
    )
    design = db.Layout()
    design.read(str(base / "as_delivered.gds"))
    domain = design.top_cell().bbox()
    wires = sorted(stream.boxes(original))
    area = info["metals_nm2"]["M2"]
    require(
        info["geometry_sha256"] == digest(formatted(wires))
        and combine.measure(rect) == area,
        "independent areas",
    )
    coarse = base / "coarse"
    fine = base / "fine"
    place.compile_placer(coarse)
    refine.build(fine)
    strict = [
        place.trial(coarse, domain, rect, area, "strict", swap)[0] for swap in (0, 1)
    ]
    print(mode, info, strict, flush=True)
    levels = {}
    reports = {}
    for name in place.LEVELS:
        first, report = place.place(
            coarse,
            design,
            name,
            {**info, "upper_nm2": W * H},
            fine=fine if name == "M2" else None,
        )
        print("Initial", name, report["total_nm2"], report["count"], flush=True)
        if name == "M2":
            require(
                len(report["per_scan_nm2"]) == 26 and report["policy"] == "combined",
                "different solver",
            )
            final, trace = advance(first, wires, area, base)
            full = area + combine.measure(final)
            require(
                report["total_nm2"] <= full and 100 * full <= 60 * W * H,
                "search result",
            )
            levels[name] = final
            reports[name] = {
                "policy": "combined",
                "edge_nm": 420,
                "strict_nm2": strict,
                "first": report,
                "trace": trace,
                "count": len(final),
                "total_nm2": full,
                "rectangles_sha256": digest(formatted(final)),
                "threshold_nm2": LIMIT,
                "reached": full >= LIMIT,
            }
        else:
            levels[name] = first
            reports[name] = report
    new, added = place.insert(original, levels)
    path = base / "diagnostic.gds"
    path.write_bytes(new)
    place.readback(db, design, path, levels, reports)
    copy = {
        "original": digest(original),
        "diagnostic": digest(new),
        "insert": added,
        "layers": reports,
    }
    sources = macro.controls(copy, original, new)
    return {
        "schema": f"sv-{pair.stage.TARGET}-fill-v1",
        "mode": mode,
        "plan": pair.stage.PLAN,
        "inputs": pair.LOCK,
        "physical": False,
        "approved": False,
        "integrated": False,
        "decision": "HOLD",
        "original": info,
        "copy": copy,
        "levels": levels,
        "streams": {k: digest(b) for k, b in sources.items()},
    }, sources


def restore(selection, original):
    """Recreate all streams without the solver. Never replace the submitted bytes."""
    info = selection["original"]
    wires = sorted(stream.boxes(original))
    require(
        info["geometry_sha256"] == digest(formatted(wires))
        and (info["width_nm"], info["height_nm"]) == (W, H),
        "M2 source",
    )
    levels = {k: sorted(map(tuple, v)) for k, v in selection["levels"].items()}
    require(set(levels) == set(place.LEVELS), "incomplete proposal")
    combine.verify(levels["M2"], wires, W, H)
    report = selection["copy"]
    for name, items in levels.items():
        layer = report["layers"][name]
        require(
            layer["total_nm2"] == info["metals_nm2"][name] + combine.measure(items)
            and layer["count"] == len(items)
            and layer["rectangles_sha256"] == digest(formatted(items)),
            "area or coordinate drift",
        )
    new, added = place.insert(original, levels)
    require(added == report["insert"], "insertion record")
    streams = macro.controls(report, original, new)
    require(
        selection["streams"] == {k: digest(v) for k, v in streams.items()},
        "stream identity",
    )
    return streams


def perform(mode, fetch, *, pair=delivery):
    # Circuit proofs evaluate the Liberty functions before opening the GDS.
    verify(fetch)
    bundle, files = pair.inspect(mode, fetch)
    doc = bundle[0]
    require(
        doc["gds_sha256"] == digest(files[GDS])
        and doc["net_sha256"] == digest(files[GATES]),
        "build selection",
    )
    target = transfer.REPORTS
    target.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory() as tmp:
        item, streams = placement(mode, files[GDS], Path(tmp), pair=pair)
    require(restore(item, files[GDS]) == streams, "different reconstruction")
    with (target / "selection.json").open("xb") as f:
        f.write(formatted(item))
    selection = digest(formatted(item))
    print(
        "SELECTION",
        mode,
        selection,
        item["streams"],
        item["copy"]["layers"]["M2"]["total_nm2"],
        "HOLD",
        flush=True,
    )
    # The identity above is final before opening the device and extraction decks.
    fork = Path("build/pdk27")
    tools = process.tools(Path("build/ihp"), fork, Path("build/tool"))
    prior = census(files, *tools[1:3])
    checks = {}
    for kind in process.KINDS:
        row = transfer.check_layout(
            (transfer.OUT / kind).resolve(),
            files,
            streams[kind],
            prior,
            tools,
            fork,
            kind,
        )
        checks[kind] = row
        (target / (kind + "-checks.json")).write_bytes(formatted(row))
        print(
            kind,
            row["drc"]["violations"],
            {k: v["match"] for k, v in row["devices"].items()},
            flush=True,
        )
    networks = {}
    totals = {}
    for k, raw in streams.items():
        _, networks[k], totals[k] = dsp_pex.extract(k, raw, tools[-1], target)
    output = {
        "schema": f"sv-{pair.stage.TARGET}-process-v1",
        "mode": mode,
        "top": TOP,
        "source": doc["pin"],
        "plan": pair.stage.PLAN,
        "inputs": pair.LOCK,
        "delivery": digest(formatted(doc)),
        "selection": selection,
        "streams": item["streams"],
        "netlists": {k: digest(files[k]) for k in (PNL, GATES)},
        "technology": technology.PIN,
        "revisions": list(technology.REVISIONS),
        "klayout": run.TOOL,
        "lvs_deck": run.DECK,
        "magic": probe.MAGIC,
        "technology_scripts": probe.PINS,
        "probe": digest((probe.HERE / "probe.tcl").read_bytes()),
        "layouts": checks,
        "networks": networks,
        "numeric": extract.quantify(totals),
        "spelling": dsp_pex.scores(totals),
        "physical": False,
        "integrated": False,
        "approved": False,
        "decision": "HOLD",
    }
    (target / "comparison.json").write_bytes(formatted(output))
    print("RESULT", mode, prior, output["numeric"], "HOLD", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=stage.MODES)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--target", choices=(78, 82), type=int, default=78)
    args = parser.parse_args()
    if args.target == 82:
        from ..density82 import delivery as above_floor

        perform(args.mode, args.fetch, pair=above_floor)
    else:
        perform(args.mode, args.fetch)
