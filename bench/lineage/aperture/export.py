"""Prepare the offline four-copy timing explorer from the held forecasts and reports."""

import argparse
import json
import re

from manufacturing.records import digest, require

from ..pulses import check, replay
from . import predict

WEB = predict.HERE.parents[2] / "docs" / "readout"
RECIPES = {"add": "Carry-select", "sub": "Prefix", "fir35": "Ripple", "fir57": "Ripple"}
TASKS = {"add": "A + B", "sub": "A − B", "fir35": "3A + 5B", "fir57": "5A + 7B"}


def payload():
    forecast = predict.freeze()
    data = json.loads((check.ROOT / "result.json").read_bytes())
    goals = {}
    for name, plan in replay.plans()[0].items():
        for case, row in plan["comparisons"].items():
            fn, arm = case.split("_")
            alt = "Graph" if arm == "graph" else RECIPES[fn]
            reports = data["probes"][case]
            probes = {}
            for key, x in row["chosen"].items():
                t = reports[key]
                require(
                    t["usable"] and t["order"] == x["prediction"]["order"],
                    "unusable or changed probe",
                )
                probes[key] = {
                    "input": x["stimulus"],
                    "bit": x["output"],
                    "lanes": row["lanes"],
                    "direct": t["order"] == "direct",
                    "controlSdf": x["control_fs"],
                    "controlSta": t["sta_control_fs"],
                    "sdf": x["prediction"]["period_fs"],
                    "sta": {
                        c: [p[0] for p in sizes]
                        for c, sizes in t["sta_period_fs"].items()
                    },
                    "controlNames": [
                        plan["logic"]["controls"][p]["register"]
                        for p in x["control_paths"]
                    ],
                }
            goals[case] = {
                "case": case,
                "task": TASKS[fn],
                "alternative": alt,
                "layout": name,
                "probes": probes,
                "predictions": forecast["trials"][arm]["corner"]
                if fn == "sub"
                else None,
            }
    require(
        len(goals) == 8 and sum(len(g["probes"]) for g in goals.values()) == 40,
        "unexpected coverage",
    )
    return {
        "units": "fs",
        "physical": False,
        "source": predict.PREDICTION,
        "rows": [goals[t + "_" + a] for t in TASKS for a in ("conventional", "graph")],
    }


def publish(write=False):
    raw = (
        "window.SV_READOUT = "
        + json.dumps(payload(), allow_nan=False, sort_keys=True, separators=(",", ":"))
        + ";\n"
    ).encode()
    file = WEB / "data.js"
    if write:
        file.write_bytes(raw)
    require(file.read_bytes() == raw, "changed measurements")
    page = WEB / "index.html"
    text = page.read_text()
    for name in (
        "../research.css",
        "readout.css",
        "compare.js",
        "readout.js",
        "data.js",
    ):
        seal = digest((WEB / name).read_bytes())[:12]
        text, n = re.subn(
            '"' + re.escape(name) + r'(?:\?v=[0-9a-f]{12})?"',
            '"' + name + "?v=" + seal + '"',
            text,
        )
        require(n == 1, "asset link")
    if write:
        page.write_text(text)
    require(text == page.read_text(), "stale display")
    print("40 matched readout trials, 8 comparisons, 3 corners. Simulated timing only.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    args = cli.add_mutually_exclusive_group(required=True)
    args.add_argument("--check", action="store_true")
    args.add_argument("--write", action="store_true")
    publish(cli.parse_args().write)
