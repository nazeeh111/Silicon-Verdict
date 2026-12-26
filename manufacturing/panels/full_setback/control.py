"""Run the carrier rule, transistor and extraction tests on one frozen negative control."""

import argparse
import json
from pathlib import Path

from characterization.shuttle27 import process
from manufacturing import dsp_pex
from manufacturing.density import place
from manufacturing.panels import extract
from manufacturing.records import digest, formatted, require

from ..tile_edge import clearance, transfer
from ..tile_edge import geometry as geo
from . import inputs as I
from . import selection as selected

DESIGN = "patch-carryflipbase"
PUBLISHED = "7626fdef25956b22f7bec51a4d354d4299594b8a"
PIN = "cce54bf64d8b197fe066a999cc1c66e856849c4bb9823f4f66ef380958beb153"


def decision():
    body = selected.RECORD.read_bytes()
    require(digest(body) == PIN, "selection changed")
    doc = json.loads(body)
    require(
        doc["decision"] == "HOLD"
        and doc["physical"] is doc["integrated"] is doc["approved"] is False
        and doc["status"]["meets"] is False,
        "negative control",
    )
    return doc


def neighbors(layers, streams, fetch):
    views = {}
    variants = {}
    for mode in geo.CASES:
        if mode == geo.SPECIAL:
            levels, models = layers, streams
        else:
            levels, models = geo.original(mode, fetch)[-2:]
        views[mode] = clearance.rim(models["bare"], levels["M2"])
        variants[mode] = {
            "stream": digest(models["filler"]),
            "edge_nm": selected.edge(levels["M2"]),
        }
    stats = clearance.enumerate_cases(views)
    return {"streams": variants, "neighbors": stats}


def images(base, layers, streams, folder):
    """Read the GDS independently of the binary writer and the movement log."""
    from klayout import db

    folder.mkdir(parents=True, exist_ok=False)
    for name, data in streams.items():
        filename = "as_delivered" if name == "bare" else name
        with (folder / (filename + ".gds")).open("xb") as fp:
            fp.write(data)
    original = db.Layout()
    original.read(str(folder / "as_delivered.gds"))
    report = dict(base[4]["copy"]["layers"])
    published = decision()
    status = published["status"]
    report["M2"] = {
        "policy": "combined",
        "edge_nm": 420,
        "total_nm2": status["coverage_nm2"],
    }
    place.readback(
        db,
        original,
        folder / "filler.gds",
        {k: sorted(map(tuple, v)) for k, v in layers.items()},
        report,
    )
    values = {}
    for variant in ("bare", "filler", "drawing"):
        layout = db.Layout()
        name = "as_delivered" if variant == "bare" else variant
        layout.read(str(folder / (name + ".gds")))
        top = layout.top_cell()
        require(
            layout.dbu == 0.001 and top.bbox() == db.Box(0, 0, I.WIDTH, I.HEIGHT),
            "wrong dimensions",
        )
        found = {}
        for purpose in (0, 22):
            region = db.Region(top.begin_shapes_rec(layout.layer(10, purpose))).merged()
            found[str(purpose)] = region.area()
        values[variant] = found
    total = status["coverage_nm2"]
    require(
        values
        == {
            "bare": {"0": I.AREA, "22": 0},
            "filler": {"0": I.AREA, "22": total - I.AREA},
            "drawing": {"0": total, "22": 0},
        },
        "wrong independent areas or purposes",
    )
    return values


def setup(fetch):
    expected = decision()
    doc, base, layers, streams = selected.check(fetch)
    header, files, observed, prior = transfer.setup("manual-" + geo.SPECIAL)
    require(
        doc == expected
        and observed["bare"] == streams["bare"]
        and digest(observed["filler"]) == doc["old_copy"],
        "wrong reference",
    )
    header.update(
        schema="sv-patch-control-1",
        design=DESIGN,
        plan=I.PLAN,
        selection=PIN,
        publication=PUBLISHED,
        streams=doc["streams"],
    )
    check = neighbors(layers, streams, fetch)
    return header, files, streams, prior, check, base, layers


def perform(fetch):
    destination = transfer.OUT
    out = transfer.REPORTS
    out.mkdir(parents=True, exist_ok=False)
    header, files, streams, prior, check, base, layers = setup(fetch)
    check["areas_nm2"] = images(base, layers, streams, destination / "readback")
    (out / "geometry.json").write_bytes(formatted(check))
    print(
        "GEOMETRY",
        check["areas_nm2"],
        check["neighbors"]["orientations"],
        check["neighbors"]["failures"],
        flush=True,
    )
    fork = Path("build/pdk27")
    tools = process.tools(Path("build/ihp"), fork, Path("build/tool"))
    layouts = {}
    for kind in process.KINDS:
        row = transfer.check_layout(
            (destination / kind).resolve(),
            files,
            streams[kind],
            prior,
            tools,
            fork,
            kind,
        )
        layouts[kind] = row
        (out / (kind + "-checks.json")).write_bytes(formatted(row))
        print(
            kind,
            row["drc"]["violations"],
            {k: v["match"] for k, v in row["devices"].items()},
            flush=True,
        )
    records, totals = {}, {}
    for kind, raw in streams.items():
        _, records[kind], totals[kind] = dsp_pex.extract(kind, raw, tools[-1], out)
    result = {
        **header,
        "layout_check": digest(formatted(check)),
        "layouts": layouts,
        "networks": records,
        "numeric": extract.quantify(totals),
        "spelling": dsp_pex.scores(totals),
    }
    result["comparison"] = process.analyze(result, prior)
    (out / "comparison.json").write_bytes(formatted(result))
    print("CHECK", DESIGN, result["comparison"], "HOLD", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--run", action="store_true")
    args = cli.parse_args()
    if args.run:
        perform(True)
    else:
        print(decision()["status"], "HOLD")
