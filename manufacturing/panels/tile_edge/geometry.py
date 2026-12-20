"""Recover the six fixed placements and optimize only the registered reduced margin."""

import argparse
import json
from pathlib import Path

from asic.carryjoint.trials import put
from manufacturing.density import combine, place, stream
from manufacturing.extraction import macro
from manufacturing.panels import bounds, diagnostic, extract
from manufacturing.panels.perimeter import propose as search
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
PLAN = "3ab6992f9749964641fb19573eed59af457c8911f960c4ddc02c125038a8a10f"
SPECIAL = "carryflipbase"
CASES = bounds.TILES
W, H = search.W, search.H
RESULTS = HERE / "records"


def conditions():
    require(
        digest((HERE / "plan.md").read_bytes()) == PLAN
        and digest((search.HERE / "strip.cpp").read_bytes()) == search.CODE
        and all(bounds.size(n) == (W, H) for n in CASES)
        and (W, H) == (202080, 154980)
        and search.TARGET * 100 == 35 * W * H,
        "changed protocol, solver or dimensions",
    )


def original(mode, fetch=False):
    conditions()
    require(mode in CASES, "outside tile experiment")
    key = "manual-" + mode
    prior = extract.verify(key)
    files, source, counts = bounds.package(mode, fetch)
    raw = files[bounds.GDS]
    _, folder, group = extract.stage(key)
    doc = json.loads((folder / "density.json").read_bytes())
    filled = group.verify(mode)
    layers = diagnostic.recover(raw, filled, doc["copy"])
    models = macro.controls(doc["copy"], raw, filled)
    require(
        {k: digest(b) for k, b in models.items()}
        == {k: r["gds"] for k, r in prior["records"].items()},
        "wrong geometry for process check",
    )
    return files, source, counts, prior, doc, layers, models


def seeds(base):
    *_, doc, layers, streams = base
    table = doc["copy"]["layers"]["M2"]["trials"]
    pool = {t["edge_nm"]: sorted(map(tuple, t["rectangles"])) for t in table}
    require(
        doc["mode"] == SPECIAL
        and [t["edge_nm"] for t in table] == [420, 210]
        and pool[210] == sorted(map(tuple, layers["M2"])),
        "seed identity",
    )
    metal = sorted(stream.boxes(streams["bare"]))
    drawn = doc["original"]["metals_nm2"]["M2"]
    for t in table:
        k = t["edge_nm"]
        combine.verify(pool[k], metal, W, H, setback=k)
        require(
            t["total_nm2"] == drawn + combine.measure(pool[k])
            and t["reached"] is (k == 210),
            "starting area",
        )
    return metal, pool, drawn


def selected(base, sweep):
    metal, pool, drawn = seeds(base)
    rows, (edge, pick) = search.search(sweep, metal, pool, drawn)
    require(
        len(rows) == 43 and edge == max(r["edge_nm"] for r in rows if r["meets"]),
        "selection mismatch",
    )
    _, _, _, _, old, layers, streams = base
    levels = {**layers, "M2": [list(b) for b in pick]}
    raw = streams["bare"]
    filled, insert = place.insert(raw, levels)
    geo = {
        "original": digest(raw),
        "diagnostic": digest(filled),
        "insert": insert,
        "layers": {
            k: {"rectangles_sha256": digest(formatted(sorted(v))), "count": len(v)}
            for k, v in levels.items()
        },
    }
    require(diagnostic.recover(raw, filled, geo) == levels, "changed underlying stream")
    outputs = macro.controls(geo, raw, filled)
    header = {
        "schema": "sv-tile-edge-1",
        "mode": SPECIAL,
        "plan": PLAN,
        "solver": search.CODE,
        "source": old["copy"]["diagnostic"],
        "geometry": geo,
        "drawn_nm2": drawn,
        "selected_nm": edge,
        "target_nm2": search.TARGET,
        "sweep_sha256": digest(formatted(sweep)),
        "trials": rows,
        "streams": {k: digest(b) for k, b in outputs.items()},
        "physical": False,
        "approved": False,
        "integrated": False,
        "decision": "HOLD",
    }
    return header, levels, outputs


def regenerate(base, folder):
    before = seeds(base)
    result = search.solve(*before)
    header, _, _ = selected(base, result)
    put(folder / "sweeps.json", formatted(result), True)
    put(folder / "selection.json", formatted(header), True)
    return header


def replay(base, folder=RESULTS):
    sweep = json.loads((folder / "sweeps.json").read_bytes())
    header, levels, outputs = selected(base, sweep)
    require(
        (folder / "selection.json").read_bytes() == formatted(header), "changed choice"
    )
    return header, levels, outputs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--solve", type=Path, help="run the line solver and retain both sweep endpoints"
    )
    parser.add_argument(
        "--folder", type=Path, default=RESULTS, help="reconstruct from these endpoints"
    )
    parser.add_argument("--fetch", action="store_true")
    opt = parser.parse_args()
    base = original(SPECIAL, opt.fetch)
    if opt.solve:
        regenerate(base, opt.solve)
    report, _, _ = replay(base, opt.solve or opt.folder)
    print("Selected", report["selected_nm"], "nm")
    for item in report["trials"]:
        if item["edge_nm"] in (
            210,
            420,
            report["selected_nm"],
            report["selected_nm"] + 5,
        ):
            print(
                item["edge_nm"],
                item["combined_nm2"],
                item["combined_nm2"] - report["target_nm2"],
                item["meets"],
            )
