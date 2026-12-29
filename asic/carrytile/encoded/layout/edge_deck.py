"""Test the two pinned perimeter proposals with the same standalone 27a tools."""

import argparse
import json
from pathlib import Path

from characterization.library import verify
from characterization.shuttle27 import process as decks
from characterization.shuttle27 import technology
from manufacturing import dsp_pex
from manufacturing.devices import run
from manufacturing.extraction import probe
from manufacturing.panels import extract
from manufacturing.panels.tile_edge import transfer
from manufacturing.records import digest, formatted, require

from ...density78 import carrier
from . import device, edge, process, stage

LOCK = {
    "carryfliptile-f8": "da6960c902a58ad0fbc70ef871b352af06ab42dfaa2686828c6dd64881697bf2",
    "carryfliptile-f32": "e096d9ba10219149598e097443ba679f303ee78257be609b8f8a9be5ca83b96e",
}
CENSUS = "839e7b956ae5dac041dd0cdd410eead8bee4b5d12d7b16674825cb5299d52dec"
RUN = 52425503511
ARTIFACT = "45d17313b6353c727c05c7ed007cea26bf378cd63c98173ccea872d579dbf67c"


def identity(mode, folder=edge.OUT):
    require(mode in LOCK and set(LOCK) == set(edge.MODES), "unexpected design")
    census = (folder / "adjacent.json").read_bytes()
    require(digest(census) == CENSUS, "adjacency census")
    source = json.loads(census)
    for name, expected in LOCK.items():
        filename = name + ".json"
        require(
            digest((folder / filename).read_bytes())
            == source["inputs"][filename]
            == expected,
            "geometry substitution",
        )
    require(
        source["first"] == device.PINS
        and source["orientations"] == 1152
        and source["conflicts"] == 0
        and source["decision"] == "HOLD",
        "unmatched adjacency result",
    )
    doc, streams = edge.consume(mode, folder)
    prior, _ = device.headers(mode)
    rows = doc["trials"]
    pos = rows.index(doc["selected"])
    require(
        len(rows) == 64
        and [r["edge_nm"] for r in rows] == list(edge.TESTS)
        and pos > 0
        and doc["reached"] is True
        and all(row["total_nm2"] < edge.TARGET for row in rows[:pos])
        and doc["selected"]["total_nm2"]
        == doc["drawn_nm2"] + edge.combine.measure(doc["boxes"])
        >= edge.TARGET
        and doc["streams"]["bare"] == prior["streams"]["bare"]
        and len(set(doc["streams"].values()) | set(prior["streams"].values())) == 5,
        "wrong selected proposal",
    )
    _, files = process.project(mode)
    info = {
        "schema": "sv-f-boundary-process-1",
        "plan": digest((stage.HERE / "edge-check.md").read_bytes()),
        "mode": mode,
        "source_receipt": device.PINS[mode],
        "geometry_run": RUN,
        "artifact_sha256": ARTIFACT,
        "selection_sha256": LOCK[mode],
        "census_sha256": CENSUS,
        "streams": doc["streams"],
        "netlists": {k: digest(files[k]) for k in (process.PNL, process.GATES)},
        "technology": technology.PIN,
        "revisions": list(technology.REVISIONS),
        "klayout": run.TOOL,
        "lvs_deck": run.DECK,
        "magic": probe.MAGIC,
        "technology_scripts": probe.PINS,
        "probe": digest((probe.HERE / "probe.tcl").read_bytes()),
        "physical": False,
        "approved": False,
        "integrated": False,
        "prospective": False,
        "decision": "HOLD",
    }
    for k in (
        "netlists",
        "technology",
        "revisions",
        "klayout",
        "lvs_deck",
        "magic",
        "technology_scripts",
        "probe",
    ):
        require(info[k] == prior[k], "different inputs " + k)
    return info, streams, files


def execute(mode):
    verify(False)
    info, streams, files = identity(mode)
    execute_identity(mode, info, streams, files)


def execute_identity(mode, info, streams, files):
    """Recheck the exact locked geometry supplied by the selected study."""
    require(
        info["mode"] == mode
        and info["streams"] == {k: digest(v) for k, v in streams.items()}
        and info["approved"] is info["physical"] is info["integrated"] is False
        and info["decision"] == "HOLD",
        "boundary identity",
    )
    out = transfer.REPORTS
    out.mkdir(parents=True, exist_ok=False)
    (out / "identity.json").write_bytes(formatted(info))
    print(
        "SELECTION", mode, digest(formatted(info)), info["streams"], "HOLD", flush=True
    )
    fork = Path("build/pdk27")
    tools = decks.tools(Path("build/ihp"), fork, Path("build/tool"))
    inventory = carrier.census(files, *tools[1:3])
    for label in ("bare", "filler"):
        row = transfer.check_layout(
            (transfer.OUT / label).resolve(),
            files,
            streams[label],
            inventory,
            tools,
            fork,
            label,
        )
        (out / (label + "-checks.json")).write_bytes(formatted(row))
        print(
            label,
            row["drc"]["violations"],
            {k: v["match"] for k, v in row["devices"].items()},
            flush=True,
        )
    networks, totals = {}, {}
    for k in device.NETS:
        _, networks[k], totals[k] = dsp_pex.extract(k, streams[k], tools[-1], out)
    doc = {
        "identity": digest(formatted(info)),
        "networks": networks,
        "numeric": extract.quantify(totals),
        "spelling": dsp_pex.scores(totals),
        "decision": "HOLD",
        "physical": False,
        "integrated": False,
        "approved": False,
    }
    (out / "networks.json").write_bytes(formatted(doc))
    print("RESULT", mode, doc["numeric"], "HOLD", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=edge.MODES)
    cli.add_argument(
        "--run",
        action="store_true",
        help="invoke the offline 27a process tools on a prepared worker",
    )
    args = cli.parse_args()
    if args.run:
        execute(args.mode)
    else:
        info, _, _ = identity(args.mode)
        print(args.mode, digest(formatted(info)), info["streams"]["filler"], "HOLD")
