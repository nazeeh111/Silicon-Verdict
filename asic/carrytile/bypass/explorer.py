"""Prepare the compact, offline source for the status-tag explorer."""

import argparse
import json

from manufacturing.records import digest, formatted, require

from . import counterpart as x
from . import cross_route, cross_score, design

ROOT = design.HERE.parents[2] / "docs/retag"
SOURCE = "877112912d549dab69e21c63e9e1ccd8a331c106"


def build():
    data = cross_score.evaluate_all(cross_route.HOME, False)
    require(
        formatted(data) == (cross_route.HOME / "results.json").read_bytes(),
        "evaluation drift",
    )
    docs = cross_score.earlier()
    for group in cross_score.ARCHIVES:
        for mode, doc, _ in cross_score.heldout(group, cross_route.HOME, False):
            docs[mode] = doc
    layouts = {}

    def point(x, y, _):
        require(0 <= x <= 202080 and 0 <= y <= 154980, "origin beyond die")
        return [x, y]

    for name, doc in docs.items():
        pos = doc["placement"]
        require(
            pos["extent_nm"] == [202080, 154980]
            and len(pos["state_origins_nm"]) == 142,
            "extent",
        )
        cal = pos["calibration_origins_nm"]
        indices = [f"delay_{n:03}" for n in range(1, 141)]
        require(
            set(cal)
            == set(indices) | {"arithmetic_gate", "bypass_gate", "carry_branch"},
            "reference list",
        )
        states = [point(*p) for p in pos["state_origins_nm"]]
        delay = [point(*cal[tag]) for tag in indices]
        require(len(set(map(tuple, states + delay))) == 282, "duplicate origins")
        config = data["settings"][name]
        order = name.split("-", 1)[0]
        tag = (
            "matched"
            if name.endswith("matched")
            else ("tagged" if name.endswith("tagged") else "D")
        )
        density = config["target"]
        gaps = {
            c: r["gaps_fs_76_82"][order][tag][(76, 82).index(density)]
            for c, r in data["scores"].items()
        }
        first = doc["methods"].index("default") * 32
        layouts[name] = {
            "order": x.ORDERS.index(order),
            "tag": tag,
            "request": density,
            "initial": config["initial"],
            "gaps": gaps,
            "direct": states[first : first + 32],
            "neural": states[32 - first : 64 - first],
            "control": states[64:],
            "delay": delay,
            "route_um": doc["signal_route_um"],
            "cells": doc["logic_cells"],
            "run": doc["pin"]["run"],
            "def": pos["def_sha256"],
            "netlist": doc["net_sha256"],
        }
    require(
        len(layouts) == 12 and len({v["def"] for v in layouts.values()}) == 12,
        "layout identities",
    )
    require(
        len({(v["order"], v["tag"], v["request"]) for v in layouts.values()}) == 12,
        "design inventory",
    )
    result = {
        "revision": SOURCE,
        "study_sha256": digest(formatted(data)),
        "layouts": layouts,
        "scores": {
            c: {"totals": r["totals"], "held_out": r["held_out"]}
            for c, r in data["scores"].items()
        },
        "evidence": "extracted_model",
        "physical": False,
        "approved": False,
    }
    return (
        "const svTagData = "
        + json.dumps(result, separators=(",", ":"), sort_keys=True)
        + ";\n"
    ).encode()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--emit", action="store_true")
    args = p.parse_args()
    raw = build()
    if args.emit:
        design.write(ROOT, {"data.js": raw})
    require((ROOT / "data.js").read_bytes() == raw, "stale explorer")
    print("Verified twelve layouts and all held-out choices", digest(raw))
