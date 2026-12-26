"""Build a local-only interactive projection of the signed decision ledger."""

import argparse
import csv
import json
from hashlib import sha256

from . import issue, measure, population, routes
from .fanout import audit, recipe, score
from .orbits import frame, judge, witness
from .program import HERE, MODES, canonical, need

DEST = HERE.parents[1] / "docs" / "sparse" / "data.js"


def truth():
    result = judge.replay()
    with (judge.ROOT / "first.csv").open() as f:
        rows = list(csv.DictReader(f))
    trial = json.loads((judge.ROOT / "trial.json").read_bytes())
    arms = {
        group["form"]: group["results"]
        for group in trial["runs"]
        if group["method"] == "sparse" and group["beam"] == 12
    }
    minimum = witness.verify()
    items = []
    for j, (r, meta) in enumerate(zip(rows, frame.checked()["cases"], strict=True)):
        choices = {"exact": minimum[j]["solution"]}
        for key in ("uniform", "weighted"):
            answers = arms[key][j]["programs"]
            choices[key] = answers[0] if answers else None
            need(
                (str(answers[0]["charge"]) if answers else "")
                == r["sparse_" + key + "_12"],
                "wrong first candidate",
            )
        items.append({**meta, "solutions": choices})
    return {
        "instances": items,
        "methods": result["methods"],
        "trial": judge.PIN["commit"],
    }


def data():
    result = measure.replay()
    forecast, actual = measure.acquire()
    score.replay()
    revised = score.read(forecast)
    alternate = json.loads(audit.INDEX.read_bytes())
    tables = {}
    for role in ("first", "replay"):
        table = {}
        proposals = issue.read(role)[1]
        for row, plan in forecast["cohorts"][role].items():
            p, m = int(row[1]), int(row[3])
            table[row] = {
                "jobs": plan["available"],
                "source_costs": {
                    k: (proposals[p, m, k] or {}).get("charge") for k in MODES
                },
                "control": plan["ballots"]["base"]["chosen"],
                "chosen": plan["ballots"]["sparse"]["chosen"],
                "pairs": plan["samples"],
            }
        tables[role] = table
    jobs = {}
    source = population.jobs()
    layout_index = json.loads(routes.INDEX.read_bytes())
    for key, row in actual.items():
        case = forecast["screen"][key]
        views = {r: measure.views(row, r) for r in measure.READINGS}
        views["branch"] = measure.views(revised[key], "literal")
        timing = {
            v: {
                s: [views[r][v, s] for r in (*measure.READINGS, "branch")]
                for s in ("both", "left", "right")
            }
            for v in ("tt", "ff", "ss")
        }
        jobs[key] = {
            "ticks": case["logic"]["ticks"],
            "ideal": case["ideal"]["period_fs"],
            "area": case["area_um2"],
            "file": case["source"],
            "map": case["map"],
            "code": source[key][2],
            "period": timing,
            "flags": row["issues"],
            "branchFlags": revised[key]["issues"],
            "branchLoads": [
                x["clock"]["root_fanout"]
                for x in revised[key].get("sides", {}).values()
            ],
            "loads": [
                len(x.get("paths", {})) for x in row.get("net_audit", {}).values()
            ],
            "audit": [x["issues"] for x in row.get("net_audit", {}).values()],
        }
    return {
        "truth": truth(),
        "jobs": jobs,
        "tables": tables,
        "counts": {
            **{k: v["qualified"] for k, v in result["views"].items()},
            "branch": sum(not row["issues"] for row in revised.values()),
        },
        "branchReceipts": [
            alternate[group]["pin"]["commit"] for group in recipe.GROUPS
        ],
        "receipts": [layout_index[f"route{p}"]["pin"]["commit"] for p in range(4)],
        "predictions": result["predictions"],
    }


def render():
    return b"globalThis.SV_SEARCH = " + canonical(data()).rstrip() + b";\n"


def write(record=False):
    payload = render()
    if record:
        DEST.parent.mkdir(parents=True, exist_ok=True)
        with DEST.open("xb") as stream:
            stream.write(payload)
    need(DEST.read_bytes() == payload, "viewer differs from experiment")
    print(DEST.name, len(payload), sha256(payload).hexdigest())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    write(cli.parse_args().record)
