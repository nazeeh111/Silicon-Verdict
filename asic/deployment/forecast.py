"""Bind the isolated outcomes before acquiring an integrated implementation."""

import argparse
import json

from manufacturing.records import formatted, require

from . import panel as p
from . import stage

FORECAST = p.RECORDS / "isolated.json"


def predictions(doc, panels):
    output = {}
    for arm in p.ARMS:
        question = doc["arms"][arm]
        t = question["task"]
        values = [panels[t][m] for m in question["methods"]]
        require(
            [v["rtl"] for v in values] == question["sha256"],
            "integrated source substitution",
        )
        costs = [v["target"] for v in values]
        ok = None not in costs
        output[arm] = {
            "task": t,
            "methods": question["methods"],
            "cost_fs": costs,
            "sha256": question["sha256"],
            "assignments": {
                side: [v[side] for v in values] for side in ("left", "right")
            },
            "predicted": p.role(*costs) if ok else "withheld",
            "first_minus_second_fs": costs[0] - costs[1] if ok else None,
        }
    return output


def freeze():
    import assess

    doc, kits = stage.designs()
    require(set(kits) == set(p.SIDES), "paired assignment inventory")
    frame, ledger = p.issue.verify()
    ice, rows, trace, before = p.evidence.load(frame, ledger)
    _, panels, groups = assess.evaluate(frame, ice, rows, before)
    results = p.issue.DATA / "observed.json"
    actual = json.loads(results.read_bytes())
    require(
        actual["groups"] == groups
        and actual["stages"] == trace
        and actual["physical"] is actual["approved"] is False,
        "isolated outcomes unavailable",
    )
    return {
        "schema": "sv-assignment-prediction-1",
        "physical": False,
        "approved": False,
        "evidence": "isolated_layout_estimates",
        "projects": p.hashfile(stage.LOCK),
        "panel": p.hashfile(p.PANEL),
        "isolated": p.hashfile(results),
        "questions": predictions(doc, panels),
    }


def check(write=False):
    data = freeze()
    if write:
        with FORECAST.open("xb") as dest:
            dest.write(formatted(data))
    require(FORECAST.read_bytes() == formatted(data), "changed integrated forecast")
    return data


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--issue", action="store_true")
    arg.add_argument("--stage", choices=p.SIDES)
    args = arg.parse_args()
    result = check(args.issue)
    print(formatted(result).decode(), p.hashfile(FORECAST))
    if args.stage:
        require(not args.issue, "publish the isolated outcomes before hardening")
        _, parts = stage.designs()
        root = stage.emit(stage.OUT / args.stage, parts[args.stage])
        print(root)
