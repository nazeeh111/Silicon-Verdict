"""Repeat the same 27a devices, density and extraction checks at the chosen setback."""

import argparse

from characterization.library import verify
from characterization.shuttle27 import technology
from manufacturing.devices import run
from manufacturing.extraction import probe
from manufacturing.records import digest, require

from ..encoded.layout import edge_deck
from . import boundary, process, process_reports, solution

MODE = boundary.MODE
LOCK = "61cf8a8d9fc265b453a14a80d434c27184902afca703630f005d1d69fc6d1936"


def identity():
    solution.check()
    home = boundary.OUT
    require(
        digest((home / solution.STAMP).read_bytes()) == LOCK,
        "different geometry identity",
    )
    doc, streams, prior = boundary.consume()
    _, files = process.project(MODE)
    require(
        len(doc["trials"]) == 64
        and doc["selected"]["edge_nm"] == 300
        and doc["streams"]["bare"] == prior["streams"]["bare"]
        and len(set(doc["streams"].values()) | set(prior["streams"].values())) == 5
        and doc["reached"]
        and doc["selected"]["total_nm2"] >= boundary.edge.TARGET,
        "not the chosen intervention",
    )
    info = {
        "schema": "sv-direct-revised-deck-1",
        "mode": MODE,
        "plan": digest(boundary.PLAN.read_bytes()),
        "geometry_run": solution.RUN,
        "artifact_sha256": solution.SHA,
        "geometry_receipt": LOCK,
        "source_receipt": digest(process_reports.REVIEW.read_bytes()),
        "selection_sha256": digest((home / "proposal.json").read_bytes()),
        "census_sha256": digest((home / "neighbors.json").read_bytes()),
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
        "measurements": 0,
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
        require(info[k] == prior[k], "different technology or netlist input " + k)
    return info, streams, files


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--run", action="store_true")
    args = cli.parse_args()
    if args.run:
        verify(False)
    sources = identity()
    print(
        "Geometry recheck",
        sources[0]["selection_sha256"],
        sources[0]["streams"],
        "HOLD",
    )
    if args.run:
        edge_deck.execute_identity(MODE, *sources)
