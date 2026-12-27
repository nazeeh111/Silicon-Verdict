"""Check the precommitted power edits on four isolated GDS controls."""

import argparse
from pathlib import Path

from characterization.shuttle27 import process
from manufacturing import dsp_pex
from manufacturing.density import place
from manufacturing.panels import extract
from manufacturing.panels.full_setback import control
from manufacturing.panels.tile_edge import geometry, transfer
from manufacturing.records import digest, formatted, require

from . import arrays, overlay

COMMIT = "b4288b2a145ec87a2002034f5e47461d3ae77b48"
SELECTION = "60495a940433b1a00e58d48d0721f425fefc4101db372f0acb4ee946256ada17"
PADS = "power-carryflipbase"
VARIANTS = ("bare", "expanded", "filler")
EXTRACT = (*VARIANTS, "drawing")


def inspect(layouts, layers, base, record, folder):
    from klayout import db

    folder.mkdir(parents=True, exist_ok=False)
    stack = {}
    paths = {}
    areas = {}
    for name in EXTRACT:
        path = folder / ("as_delivered.gds" if name == "expanded" else name + ".gds")
        paths[name] = path
        with path.open("xb") as f:
            f.write(layouts[name])
        lay = db.Layout()
        lay.read(str(path))
        top = lay.top_cell()
        require(
            lay.dbu == 0.001
            and top.name == place.TOP
            and top.bbox() == db.Box(0, 0, 202080, 154980),
            "database unit or block boundary",
        )
        stack[name] = lay
        areas[name] = {
            str(dt): db.Region(top.begin_shapes_rec(lay.layer(10, dt))).merged().area()
            for dt in (0, 22)
        }
    original, expanded, total = record["checks"]["union_nm2"]
    require(
        areas
        == {
            "bare": {"0": original, "22": 0},
            "expanded": {"0": expanded, "22": 0},
            "filler": {"0": expanded, "22": total - expanded},
            "drawing": {"0": total, "22": 0},
        },
        "unexpected purpose or overlay area",
    )

    def drawing(name):
        lay = stack[name]
        return db.Region(lay.top_cell().begin_shapes_rec(lay.layer(10, 0))).merged()

    bare = drawing("bare")
    new = drawing("expanded")
    require((drawing("filler") ^ new).is_empty(), "fill changed conductors")
    adds = db.Region()
    overlaps = db.Region()
    for entry in record["selection"]["edits"]:
        x, y = entry["at"]
        adds.insert(db.Box(*entry["new"]))
        overlaps.insert(db.Box(x - 920, y - 145, x + 920, y + 145))
    require(
        ((bare & adds) ^ overlaps).is_empty()
        and ((bare + adds).merged() ^ new).is_empty(),
        "non-pad change or unexpected metal contact",
    )
    report = dict(base[4]["copy"]["layers"])
    report["M2"] = {"policy": "combined", "edge_nm": 420, "total_nm2": total}
    place.readback(
        db,
        stack["expanded"],
        paths["filler"],
        {k: sorted(map(tuple, v)) for k, v in layers.items()},
        report,
    )
    return areas


def setup(fetch):
    require(
        digest(overlay.RECORD.read_bytes()) == SELECTION, "uncommitted power geometry"
    )
    decision, base, layers, streams = overlay.recover(fetch)
    header, files, current, prior = transfer.setup("manual-" + geometry.SPECIAL)
    require(
        streams["bare"] == current["bare"]
        and digest(current["bare"]) == arrays.GDS
        and digest(current["filler"]) == control.decision()["old_copy"],
        "wrong unedited control",
    )
    header.update(
        schema="sv-powerpads-process-1",
        design=PADS,
        plan=arrays.PLAN,
        selection=SELECTION,
        publication=COMMIT,
        streams=decision["geometry"]["digests"],
    )
    check = control.neighbors(
        layers, {"bare": streams["expanded"], "filler": streams["filler"]}, fetch
    )
    return header, files, streams, prior, check, base, layers, decision


def compare(report, prior):
    # Apply the existing inventory, device controls, deck-flag and extraction
    # checks once for each bare control. Keep the two comparisons distinct.
    results = {}
    for reference in ("bare", "expanded"):
        subset = {"bare": reference, "filler": "filler", "drawing": "drawing"}
        view = {
            "layouts": {k: report["layouts"][subset[k]] for k in process.KINDS},
            **{
                name: {k: report[name][v] for k, v in subset.items()}
                for name in ("networks", "streams")
            },
        }
        results[reference] = process.analyze(view, prior)
    return results


def run():
    out = transfer.REPORTS
    out.mkdir(parents=True, exist_ok=False)
    header, files, streams, prior, check, base, layers, decision = setup(True)
    check["areas_nm2"] = inspect(
        streams, layers, base, decision, transfer.OUT / "readback"
    )
    (out / "geometry.json").write_bytes(formatted(check))
    print(
        "Re-read",
        check["areas_nm2"],
        check["neighbors"]["orientations"],
        check["neighbors"]["failures"],
    )
    fork = Path("build/pdk27")
    tools = process.tools(Path("build/ihp"), fork, Path("build/tool"))
    layout = {}
    for name in VARIANTS:
        row = transfer.check_layout(
            (transfer.OUT / name).resolve(),
            files,
            streams[name],
            prior,
            tools,
            fork,
            name,
        )
        layout[name] = row
        (out / (name + "-checks.json")).write_bytes(formatted(row))
        print(
            name,
            row["drc"]["violations"],
            {k: v["match"] for k, v in row["devices"].items()},
            flush=True,
        )
    networks, obs = {}, {}
    for name in EXTRACT:
        _, networks[name], obs[name] = dsp_pex.extract(
            name, streams[name], tools[-1], out
        )
    report = {
        **header,
        "layout_check": digest(formatted(check)),
        "layouts": layout,
        "networks": networks,
        "numeric": extract.quantify(obs),
        "spelling": dsp_pex.scores(obs),
    }
    report["comparison"] = compare(report, prior)
    (out / "comparison.json").write_bytes(formatted(report))
    print(report["comparison"], "HOLD")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--run", action="store_true", required=True)
    cli.parse_args()
    run()
