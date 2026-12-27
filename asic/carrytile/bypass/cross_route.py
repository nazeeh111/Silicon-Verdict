"""Evaluate both assignments of a registered density change on the routed gates."""

import argparse
import json
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

from asic.carryjoint.placement import locate
from asic.carryspan import timing
from asic.carryspan.delivery import isolated
from characterization.library import verify as libraries
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from .. import proof
from ..density78 import placement
from . import counterpart as x
from . import design, project, review, verify

SOURCE = "c54800e4c9ba64ed34e01e910ea3ae1b01d4fe22"
LOCK = "1375f206865651b7146ff4e616a743025669ce210af5d283dc75488f7e1cdc3c"
HASH = "1db493bfe0eaacb1bc232f25b7adf41840326b64c928fd8198048dc7a13d062f"
HOME = review.HOME / "crossed"
JOBS = {
    "carrytile-d82": 161189358110,
    "carryfliptile-d82": 161189554525,
    "carrytile-76-tagged": 161189787329,
    "carryfliptile-76-tagged": 161189904457,
    "carrytile-76-matched": 161189997791,
    "carryfliptile-76-matched": 161190370744,
}
GROUPS = {"broadcast": "d82", "tagged": "76-tagged", "matched": "76-matched"}


def pins():
    data = (HOME / "pins.json").read_bytes()
    require(
        digest(data) == HASH and digest(x.LOCK.read_bytes()) == LOCK,
        "crossed layout registry",
    )
    registry = json.loads(data)
    require(
        set(registry) == set(x.MODES)
        and len({r["run"] for r in registry.values()}) == 6
        and all(
            v["mode"] == k and v["revision"] == SOURCE for k, v in registry.items()
        ),
        "six different projects",
    )
    return registry


def modes(group):
    require(group in GROUPS, "unknown comparison")
    return [order + "-" + GROUPS[group] for order in x.ORDERS]


def settings():
    spec = SimpleNamespace(PINS=pins())
    pairs = {
        target: ({m: j for m, j in JOBS.items() if x.parent(m)[2] == target}, spec)
        for target in (76, 82)
    }
    return placement.verify(logs=HOME, pairs=pairs, home=HOME)


def solve(text, mode):
    order, case = x.split(mode)
    version = {"d82": "published", "76-tagged": "tagged", "76-matched": "matched"}[case]
    topology = proof.Network(text).structure()
    net = text.encode("ascii")
    row = verify.prove(net, order, version)
    require(digest(formatted(topology)) == row["topology_sha256"], "wrong topology")
    return {
        "mode": mode,
        "version": version,
        "topology": topology,
        "registers": row["state_functions"],
        "net": digest(net),
        **row,
    }


def inspect(mode):
    spec = x.specification(mode)
    bundle, files = isolated(mode, pins()[mode], False, spec, LOCK, solve)
    doc = bundle[0]
    require(
        doc["relation"]["net"] == doc["net_sha256"] == digest(bundle[1])
        and doc["process"]["PDK"] == "ihp-sg13cmos5l"
        and doc["process"]["FLOW_VERSION"] == "3.1.0rc1"
        and len(doc["prechecks"]) == 10
        and doc["fanout"] == {"violations": 0}
        and doc["decision"] == "HOLD"
        and doc["physical"]
        is doc["qualified_for_hardware"]
        is doc["approved_for_submission"]
        is False,
        "layout verification",
    )
    raw = files[f"final/def/{project.TOP}.def"]
    doc.update(
        mode=mode,
        target_density=x.parent(mode)[2],
        applied_max_fanout=10,
        def_sha256=digest(raw),
        placement=locate(raw, bundle[1], doc["registers"], doc["methods"]),
    )
    return bundle


def collect(group, sta):
    reports = timing.REPORTS
    require(not reports.exists(), "existing output")
    for mode in modes(group):
        bundle = inspect(mode)
        doc = bundle[0]
        design.write(reports, {mode + "-delivery.json": formatted(doc)})
        print(
            "delivery",
            mode,
            doc["net_sha256"],
            doc["gds_sha256"],
            doc["hold_slack_ns"],
            flush=True,
        )
        for corner in CORNERS:
            timing.record(mode, bundle, corner, sta)
            key = mode + "-" + corner
            raw = json.loads((reports / (key + ".json")).read_bytes())
            summary = timing.decode(raw, mode, corner, doc)
            require(
                formatted(summary) == (reports / (key + ".rpt")).read_bytes(),
                "lost timing data",
            )
            for sign in ("rise", "fall"):
                require(
                    all(
                        int(v["end_direction"]) == int(sign == "fall")
                        for v in summary["bypass"][sign][:64]
                    ),
                    "wrong bypass control",
                )
            print("verified", mode, corner, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=GROUPS)
    parser.add_argument("--sta", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    libraries(args.fetch)
    settings()
    ids = [
        pins()[mode][k] for mode in modes(args.group) for k in ("evidence", "kit_tree")
    ]
    with review.detached(ids) if args.fetch else nullcontext():
        collect(args.group, args.sta.resolve())
