"""Authenticated device-level inputs for all delayed-data macro attempts."""

import json
import re
import subprocess
from pathlib import Path

from manufacturing.devices.sources import GATES, GDS, PNL
from manufacturing.records import REPOSITORY, REV, digest, require

HERE = Path(__file__).resolve().parent
RECORDS = HERE / "devices"
MODES = {
    "offset": ("offset/records", "50553544789", "1x1"),
    "offsetwide": ("offset/records", "50553999371", "1x2"),
    "offsetswapwide": ("offset/records", "50554007023", "1x2"),
    "carrysquare": ("carryline/records", "50565962782", "2x2"),
    "carryflipsquare": ("carryline/records", "50565988812", "2x2"),
    "carryseven": ("carryline/records/repair", "50570234350", "2x2"),
    "carryflipseven": ("carryline/records/repair", "50570249031", "2x2"),
    "carryspace": ("carryline/records/repair", "50572363858", "2x2"),
    "carryflipspace": ("carryline/records/repair", "50572374684", "2x2"),
    "carryspan": ("carryspan/records", "50573071939", "1x2"),
    "carryflipspan": ("carryspan/records", "50573083177", "1x2"),
}
JOINT = {
    "carryjoint60": ("carryjoint/records", "50633816792", "2x2"),
    "carryflipjoint60": ("carryjoint/records", "50633827537", "2x2"),
    "carryjoint": ("carryjoint/records", "50631351008", "2x2"),
    "carryflipjoint": ("carryjoint/records", "50631355039", "2x2"),
}
TILES = {
    "carrytile": ("carrytile/records", "50653741708", "1x1"),
    "carryfliptile": ("carrytile/records", "50653750178", "1x1"),
    "carryrace": ("carrytile/records", "50653758263", "1x1"),
    "carryfliprace": ("carrytile/records", "50653766008", "1x1"),
    "carrybase": ("carrytile/records", "50653773418", "1x1"),
    "carryflipbase": ("carrytile/records", "50653782478", "1x1"),
}
LAYOUTS = {**MODES, **JOINT, **TILES}
AREA = {"1x1": 31318.4, "1x2": 63400.6, "2x2": 131620.0}


def record(mode, fetch=False):
    path, run, shape = LAYOUTS[mode]
    doc = json.loads((HERE.parent / path / (mode + ".json")).read_bytes())
    pin = doc["pin"]
    require(
        pin["mode"] == mode
        and pin["run"] == run
        and doc.get("tiles", shape) == shape
        and doc["run"] == REPOSITORY + "/actions/runs/" + run
        and doc["commit"] == pin["revision"]
        and re.fullmatch("[a-f0-9]{40}", pin["evidence"])
        and doc["area_um2"] == AREA[shape]
        and doc["decision"] == "HOLD"
        and doc["physical"] is doc["approved_for_submission"] is False
        and doc["process"]["PDK_VERSION"] == REV,
        "mismatched layout record",
    )
    if fetch:
        subprocess.run(
            [
                "git",
                "fetch",
                "--no-tags",
                "--no-write-fetch-head",
                REPOSITORY + ".git",
                pin["evidence"],
            ],
            check=True,
        )
    return {**doc, "tiles": shape, "stage": mode}, pin


def inputs(mode):
    doc, pin = record(mode)

    def get(key):
        return subprocess.check_output(["git", "show", pin["evidence"] + ":" + key])

    manifest = get("manifest.json")
    m = json.loads(manifest)
    require(
        digest(manifest) == pin["manifest_sha256"]
        and m["html_url"] == doc["run"]
        and m["conclusion"] == "success"
        and m["run_attempt"] == 1
        and m["head_sha"] == doc["commit"]
        and m["path"] == ".github/workflows/recurrence.yaml",
        "wrong GDS archive",
    )
    files = {k: get(k) for k in (GDS, GATES, PNL)}
    require(
        all(digest(v) == m["files"][k] for k, v in files.items())
        and doc["gds_sha256"] == digest(files[GDS])
        and doc["net_sha256"] == digest(files[GATES]),
        "mismatched circuit",
    )
    return doc, m, files, pin
