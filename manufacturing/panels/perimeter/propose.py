"""Optimize a conditional fill copy. The registered TT submission bytes remain untouched."""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from characterization.shuttle27 import process, technology
from manufacturing import dsp_pex, fourway
from manufacturing.density import combine, place, stream
from manufacturing.devices import drc, run, schematic
from manufacturing.devices.sources import GDS, PNL
from manufacturing.extraction import macro
from manufacturing.panels import bounds, diagnostic, extract
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
STAGE = "process-perimeter"
REPORTS = process.OUT.parent / "perimeter/reports"
PREFIX = "audit/carrier27/perimeter/reports/"
PLAN = "6cc542b2d82e8a898aa22785da5614f1f95204cbe1b831b8b9e1eb47b801ea16"
CODE = "91bf282d022032020d105e36a47a797a7f75d3e60875db588c7efa048004eccc"
W, H = bounds.size("four")
TARGET = W * H * 35 // 100
EDGES = range(210, 421, 5)


def initial():
    require(
        digest((HERE / "plan.md").read_bytes()) == PLAN
        and digest((HERE / "strip.cpp").read_bytes()) == CODE
        and TARGET * 100 == W * H * 35,
        "changed protocol",
    )
    header, files, streams, previous = process.inputs("four")
    doc = json.loads(fourway.payload("four")["diagnostic/density.json"])
    item = doc["copy"]
    body = files[GDS]
    require(body == streams["bare"] and digest(body) == item["original"], "layout")
    layers = diagnostic.recover(body, streams["filler"], item)
    metal = sorted(stream.boxes(body))
    seeds = {
        t["edge_nm"]: sorted(map(tuple, t["rectangles"]))
        for t in item["layers"]["M2"]["trials"]
    }
    require(
        set(seeds) == {210, 420} and sorted(map(tuple, layers["M2"])) == seeds[210],
        "seed pair",
    )
    existing = doc["original"]["metals_nm2"]["M2"]
    for edge, boxes in seeds.items():
        combine.verify(boxes, metal, W, H, setback=edge)
    return header, files, previous, layers, metal, seeds, existing


def verify(boxes, drawn, edge):
    require(edge in EDGES and boxes and boxes == sorted(boxes), "setback or order")
    require(all(type(v) is int for r in boxes for v in r), "integer grid")
    # 210 is the least restrictive registered margin. Check the actual
    # larger border below. The existing code covers spacing and width.
    combine.verify(boxes, drawn, W, H, setback=210)
    require(
        all(min(a, b, W - c, H - d) >= edge for a, b, c, d in boxes),
        "perimeter clearance",
    )


def clip(boxes, edge):
    result = []
    for a, b, c, d in boxes:
        a, b, c, d = max(a, edge), max(b, edge), min(c, W - edge), min(d, H - edge)
        if c - a >= 1000 and d - b >= 1000:
            result.append((a, b, c, d))
    return sorted(result)


def line(exe, boxes, metal, existing, edge):
    design = f"{W} {H} {len(metal)} {len(boxes)} {existing}\n"
    body = design + "".join(
        " ".join(map(str, x)) + "\n" for group in (metal, boxes) for x in group
    )
    proc = subprocess.run(
        [str(exe), "edge", str(edge // 5)],
        input=body,
        text=True,
        capture_output=True,
        check=True,
        timeout=4200,
    )
    trial = sorted(tuple(map(int, s.split())) for s in proc.stdout.splitlines())
    return {
        "rectangles": trial,
        "passes": [list(map(int, s.split())) for s in proc.stderr.splitlines()],
    }


def solve(metal, seeds, existing):
    with TemporaryDirectory() as folder:
        exe = Path(folder) / "pack"
        subprocess.run(
            [
                "c++",
                "-O3",
                "-std=c++17",
                "-Wall",
                "-Wextra",
                "-Werror",
                str(HERE / "strip.cpp"),
                "-o",
                str(exe),
            ],
            check=True,
            timeout=900,
        )
        result = {}
        for e in (420, 210):
            block = line(exe, seeds[e], metal, existing, e)
            print("LINE", e, block["passes"], flush=True)
            result[str(e)] = block
        return result


def search(swept, metal, seeds, existing):
    require(set(swept) == {"210", "420"}, "missing setback")
    endpoints = {}
    for edge, boxes in seeds.items():
        solution = swept[str(edge)]
        current = list(map(tuple, solution["rectangles"]))
        verify(current, metal, edge)
        total = combine.measure(boxes)
        size = len(boxes)
        for j, record in enumerate(solution["passes"]):
            i, axis, edits, count, amount, final = record
            require(
                (i, axis) == divmod(j, 2)
                and all(type(n) is int for n in record)
                and amount + existing == final
                and amount >= total
                and (edits > 0 if amount > total else edits == 0 and count == size),
                "unaccounted pass",
            )
            total = amount
            size = count
        require(
            len(solution["passes"]) == 8
            and size == len(current)
            and combine.measure(current) == total,
            "sweep census",
        )
        endpoints[edge] = current
    table = []
    best = None
    for edge in EDGES:
        clipped = clip(endpoints[210], edge)
        combined = combine.merge(clipped, endpoints[420])
        verify(combined, metal, edge)
        total = existing + combine.measure(combined)
        table.append(
            {
                "edge_nm": edge,
                "count": len(combined),
                "combined_nm2": total,
                "clipped_nm2": existing + combine.measure(clipped),
                "set_sha256": digest(formatted(combined)),
                "meets": total >= TARGET,
            }
        )
        if total >= TARGET:
            best = (edge, combined)
    require(best is not None, "lost previous passing geometry")
    return table, best


def reconstruct(swept, data):
    source, files, _, original, metal, seeds, existing = data
    table, (edge, selected) = search(swept, metal, seeds, existing)
    levels = {**original, "M2": [list(box) for box in selected]}
    raw = files[GDS]
    filled, stamp = place.insert(raw, levels)
    geometry = {
        "original": digest(raw),
        "diagnostic": digest(filled),
        "insert": stamp,
        "layers": {
            k: {"count": len(v), "rectangles_sha256": digest(formatted(sorted(v)))}
            for k, v in levels.items()
        },
    }
    require(diagnostic.recover(raw, filled, geometry) == levels, "round trip")
    streams = macro.controls(geometry, raw, filled)
    header = {
        **source,
        "schema": "sv-perimeter-1",
        "plan": PLAN,
        "method": CODE,
        "streams": {k: digest(v) for k, v in streams.items()},
        "original_area_nm2": existing,
        "target_area_nm2": TARGET,
        "edge_nm": edge,
        "selection": table,
        "geometry": geometry,
        "seed_nm2": {str(k): existing + combine.measure(v) for k, v in seeds.items()},
    }
    return header, streams


def check_tools(header, streams, data, tools, pdk):
    _, files, earlier, *_ = data
    deck, spice, cdl, rc = tools
    gds = streams["filler"]
    path = REPORTS.parent / "check"
    scratch = path.resolve()
    inventory = schematic.stage(
        files[PNL],
        gds,
        spice,
        cdl,
        scratch,
        expected_counts=earlier["inventory"]["devices_with_multiplicity"],
    )
    inventory["revision"] = technology.REVISIONS[1]
    devices = {v: run.compare(deck, scratch, "deep", v) for v in schematic.FAULTS}
    rules = scratch / "rules"
    rules.mkdir()
    verdict = drc.run_deck(
        "perimeter", pdk.resolve(), rules, "carrier27", gds, diagnostic=True
    )
    checks = {
        "inventory": inventory,
        "devices": devices,
        "rules": process.fields(verdict, process.DRC_KEYS),
    }
    (REPORTS / "checks.json").write_bytes(formatted(checks))
    rows = {}
    values = {}
    for name, stream_data in streams.items():
        _, rows[name], values[name] = dsp_pex.extract(name, stream_data, rc, REPORTS)
    report = {
        **header,
        "networks": rows,
        "numeric": extract.quantify(values),
        "spelling": dsp_pex.scores(values),
    }
    (REPORTS / "summary.json").write_bytes(formatted(report))
    print(
        "DRC",
        verdict["violations"],
        "LVS",
        {k: x["match"] for k, x in devices.items()},
        "proposal",
        digest(formatted(report)),
        "HOLD",
        flush=True,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--inputs", action="store_true")
    args = cli.parse_args()
    data = initial()
    _, _, _, _, metal, seeds, existing = data
    if args.inputs:
        print("CHECK", len(metal), len(seeds[420]), len(seeds[210]), existing, TARGET)
        return
    carrier = Path("build/pdk27")
    tools = process.tools(Path("build/ihp"), carrier, Path("build/tool"))
    REPORTS.mkdir(exist_ok=False, parents=True)
    swept = solve(metal, seeds, existing)
    (REPORTS / "sweeps.json").write_bytes(formatted(swept))
    header, streams = reconstruct(swept, data)
    print("SETBACK", header["edge_nm"], header["selection"][-1], flush=True)
    check_tools(header, streams, data, tools, carrier)


if __name__ == "__main__":
    main()
