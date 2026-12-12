"""Solve the all-pairs follow-up and retain solver inputs and derived decisions."""

import argparse
import csv
import json
from collections import defaultdict

from manufacturing.comparison import ARMS
from manufacturing.records import formatted

from .analyze import csv_data, export
from .gates import execute
from .model import Net, digest_row, vector
from .polarity import (
    BUILD,
    HERE,
    LABELS,
    VIEW,
    candidates,
    inputs,
    mounts,
    require,
    sha,
    verify,
)
from .symbolic import HEADER, LEVELS, Lane, block, consensus, witness

DIGEST = "f432af133d91d3f9a67fd1eeb8912ae647ac6935f7a35ba01568b772d3ce078c"
SCREEN = "5a08ccf6b46778df0adeff009d963a7287d8ee65b7c3e9323346070f9752d189"


def assemble(key, record, net, views, groups, baseline):
    device = Net(net, record["registers"])
    tasks = defaultdict(list)
    for c in VIEW:
        for entry in candidates(views[c], groups):
            row = baseline[key, c, entry["endpoint"]]
            require(digest_row(entry) == row["pin_record_sha256"], "pin chain drift")
            n = int(row["lane"])
            require(
                groups[entry["endpoint"][:-2]] == f"capture_{n:02d}",
                "wrong destination",
            )
            desc = device.path(entry, row["edge_bits"], n)
            require(desc["output"] == int(row["output_bit"]), "wrong bit")
            tasks[n].append((row, desc))
    code = HEADER.copy()
    items = []
    for n in range(2, 14):
        require(len(tasks[n]) == 24, "partial lane")
        logic = Lane(n, device.cone(n))
        code.extend(["(push 1)", *logic.body, *block(logic.wrong)])
        items.append(None)
        for row, desc in tasks[n]:
            for key_query, formula in zip(LEVELS, logic.queries(desc), strict=True):
                code.extend(block(formula))
                items.append((row, desc, logic, key_query, formula))
        code.append("(pop 1)")
    code.append("(exit)")
    return device, "\n".join(code) + "\n", items


def decide(items, answers):
    rows = []
    scenes = defaultdict(list)
    for item, ok in zip(items, answers, strict=True):
        if item is None:
            require(not ok, "symbolic arithmetic counterexample")
            continue
        r, desc, model, level, condition = item
        if level == "direction":
            rows.append(
                {
                    k: r[k]
                    for k in [
                        "layout",
                        "corner",
                        "lane",
                        "output_bit",
                        "limiting",
                        "endpoint",
                    ]
                }
            )
        x = rows[-1]
        require(x["endpoint"] == r["endpoint"], "mismatched query")
        existing = any(int(r[label + "_" + level]) for label in ("single", "common"))
        require(ok or not existing, "previous witness contradicts solver")
        x[level] = int(ok)
        if level != "robust":
            continue
        require(x["direction"] >= x["settled"] >= x["robust"], "feasibility not nested")
        x["previous_robust"] = int(existing)
        x["additional_witness"] = ""
        if ok and not existing:
            pair = witness(model, condition)
            require(pair[0] != pair[1], "stationary witness")
            x["additional_witness"] = bytes(vector(pair)).hex()
            scenes[pair].append(desc)
    require(len(rows) == 288, "wrong case size")
    return rows, scenes


def summarize(rows, labels):
    require(len(rows) == 288, "wrong population")
    limiting = [x for x in rows if int(x["limiting"])]
    require(
        {(int(x["lane"]), x["corner"]) for x in limiting}
        == {(i, c) for i in range(2, 14) for c in VIEW},
        "missing limiting reports",
    )
    result = {}
    for level in LEVELS:
        arms = []
        for arm in labels:
            paths = [x for x in limiting if int(x["lane"]) in ARMS[arm]]
            require(len(paths) >= 12, "incomplete contrast")
            if all(x[level] for x in paths):
                arms.append(arm)
        result[level] = {
            "paths": sum(x[level] for x in rows),
            "limiting": sum(x[level] for x in limiting),
            "contrasts_25ps": arms,
        }
    return {
        "reported": len(rows),
        "limiting": len(limiting),
        "static_25ps": labels,
        "new_witnesses": sum(bool(x["additional_witness"]) for x in rows),
        "levels": result,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--write", action="store_true")
    a = parser.parse_args()
    verify()
    records, signatures = mounts(a.fetch)
    before = HERE / "paths.csv"
    summary = HERE / "summary.json"
    require(
        sha(before.read_bytes()) == DIGEST and sha(summary.read_bytes()) == SCREEN,
        "changed prior study",
    )
    previous = json.loads(summary.read_text())["results"]
    with before.open() as f:
        baseline = {
            (r["layout"], r["corner"], r["endpoint"]): r for r in csv.DictReader(f)
        }
    require(len(baseline) == 2304, "missing baseline")
    all_rows = []
    overview = {}
    for key in LABELS:
        record = records[key]
        net, groups, views, _ = inputs(key, record, signatures)
        circuit, script, items = assemble(key, record, net, views, groups, baseline)
        work = BUILD / key
        work.mkdir(exist_ok=True, parents=True)
        (work / "all-pairs.smt2").write_bytes(script.encode())
        votes = consensus(script, len(items))
        rows, scenes = decide(items, votes)
        stats = summarize(rows, previous[key]["static_25ps"])
        stats.update(
            queries_per_solver=len(items),
            smt2_sha256=sha(script.encode()),
            answers_sha256=sha(bytes(votes)),
        )
        if scenes:
            stats["additional_gates"] = execute(
                key + "-unrestricted",
                net,
                circuit,
                scenes,
                record["registers"] == 400,
                True,
            )
        all_rows.extend(rows)
        overview[key] = stats
        print(key, stats["levels"], stats["new_witnesses"], flush=True)
    table = csv_data(all_rows)
    report = formatted(
        {
            "physical": False,
            "authorized_for_testing": False,
            "scope": "ordered_operands_settled_boolean",
            "solvers": ["z3", "yices-smt2"],
            "query_domain": 2**32,
            "prior_sha256": DIGEST,
            "csv_sha256": sha(table),
            "layouts": overview,
        }
    )
    export("all-pairs.csv", table, a.write)
    export("all-pairs.json", report, a.write)


if __name__ == "__main__":
    main()
