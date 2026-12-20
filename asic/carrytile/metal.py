"""Replay the original density scans on detached diagnostic copies only."""

import argparse
import json

from asic.carryjoint.trials import put
from manufacturing.panels import bounds, diagnostic
from manufacturing.records import REPOSITORY, digest, require, tree

from . import stage

RUNS = {
    "carrytile": {
        "run": "50670133392",
        "commit": "ca38f2d5e56d47dc44076232a411363d20c58646",
        "source": "88325bee4c6473ed8b274ed64acb160b97d9e676",
        "manifest_sha256": "5840332a2db84a9484cc0d5dec360595a11ccde4ee3dd5f440a41ff5930d99ca",
        "count": 3,
        "size": 21691,
    },
    "carryfliptile": {
        "run": "50670142210",
        "commit": "886b8ac4b774a732a3f08b8ad8148fcce3717951",
        "source": "88325bee4c6473ed8b274ed64acb160b97d9e676",
        "manifest_sha256": "ae4ad773ccc22b1059dd4894887043400fe7e61ba52ac257d46edc979bdf7292",
        "count": 3,
        "size": 21587,
    },
    "carryrace": {
        "run": "50670153756",
        "commit": "1e1ef6041c83c952a01fa42d913ca81ea5dd121d",
        "source": "88325bee4c6473ed8b274ed64acb160b97d9e676",
        "manifest_sha256": "d68923609b7266a9507f407ad5bfbaffd476594ea7bd92d9ad6443e56a9b3019",
        "count": 3,
        "size": 21130,
    },
    "carryfliprace": {
        "run": "50670165127",
        "commit": "a24f38f90f0433170f85abbf0eb674008f5c2b84",
        "source": "88325bee4c6473ed8b274ed64acb160b97d9e676",
        "manifest_sha256": "310d1bd4bbc83c495e9b914e8e0ae96def82cfc39d72b300b2cdaf5429722eee",
        "count": 3,
        "size": 21594,
    },
    "carrybase": {
        "run": "50679484485",
        "commit": "07265d46bd1b79e301ba6de55da8499af2bb55ec",
        "source": "c013fb0e39ee7a699665ac1deb3ccbc93ae60eff",
        "manifest_sha256": "fb6152e982802d06051c15dadc725b9bb7e9bfac9d2e3678079c90a593e39f10",
        "count": 3,
        "size": 21747,
    },
    "carryflipbase": {
        "run": "50679490444",
        "commit": "feaf1c44cc9e95a17db60fb61482e8cbbe557886",
        "source": "c013fb0e39ee7a699665ac1deb3ccbc93ae60eff",
        "manifest_sha256": "dfe03746479e89090ad8d9a37a4035ef9354b6fc05b06753117b46d3bd4e2c30",
        "count": 3,
        "size": 21861,
    },
}


def check(mode, *, capture=False, fetch=False, raw=False):
    pin = RUNS[mode]
    folder = bounds.BASE / mode
    keys = ("manifest.json", *diagnostic.FILES)
    if capture or fetch or raw:
        data = tree(pin["commit"], fetch)
        for name in keys:
            b = data[name if name == "manifest.json" else "audit/" + name]
            put(folder / name, b, capture)
    body = (folder / "manifest.json").read_bytes()
    doc = json.loads(body)
    require(
        digest(body) == pin["manifest_sha256"] == diagnostic.PINS[mode]
        and doc["head_sha"] == pin["source"]
        and doc["run_attempt"] == 1
        and doc["path"] == ".github/workflows/fill-demo.yml"
        and doc["html_url"] == REPOSITORY + "/actions/runs/" + pin["run"]
        and doc["conclusion"] == "success"
        and len(doc["files"]) == pin["count"] == 3
        and [v["name"] for v in doc["artifacts"]]
        == ["audit-dsp-density-" + pin["source"]]
        and doc["files"]
        == {"audit/" + n: digest((folder / n).read_bytes()) for n in diagnostic.FILES},
        "wrong first scan",
    )
    item = json.loads((folder / "density.json").read_bytes())
    diagnostic.identity(mode, item)
    if capture or raw or fetch:
        diagnostic.verify(mode, fetch)
    require(
        item["copy"]["diagnostic_only"] is True
        and item["copy"]["approved"] is item["physical"] is False
        and item["decision"] == "HOLD",
        "unexpected delivery status",
    )
    return item


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", nargs="?", choices=stage.MODES)
    kind = p.add_mutually_exclusive_group()
    kind.add_argument("--capture", action="store_true", help=argparse.SUPPRESS)
    kind.add_argument("--fetch", action="store_true")
    kind.add_argument("--raw", action="store_true")
    args = vars(p.parse_args())
    label = args.pop("mode")
    require(set(RUNS) == set(stage.MODES), "missing layout")
    for mode in [label] if label else stage.MODES:
        record = check(mode, **args)
        w, h = bounds.size(mode)
        print(
            mode,
            round(100 * record["copy"]["layers"]["M2"]["total_nm2"] / (w * h), 5),
            "markers",
            record["copy"]["rules"]["markers"],
            "HOLD",
        )
