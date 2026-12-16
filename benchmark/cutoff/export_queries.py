"""Publish the fixed 88-task replay, with the original execution order for every trace."""

import argparse
import json
import re

import certificate as audit

HERE = audit.HERE.parents[1] / "docs/queries"


def dataset():
    audit.census()
    results = audit.load("results")
    audit.check(
        results["eligible"] == 88 and results["census"] is not None,
        "only a complete census can be shown",
    )
    tags = audit.load("programs")["sample"]
    records = audit.load("proofs")["proofs"]
    choices = audit.load("forecast")["selected"]
    layouts = [audit.read_stage(k) for k in audit.K]
    labels = audit.M
    dataset = {}
    for t in tags:
        source = records[t]
        table = [
            [
                item[t + "_" + k]["routed"]["views"]["tt"]["period_fs"]
                for item in layouts
            ]
            for k in labels
        ]
        traces = {}
        for name, trace in {**source["formal"], "witness": source["witness"]}.items():
            audit.blind(trace)
            seq = []
            for k, j, value in trace["trace"]:
                i = labels.index(k)
                audit.check(value == table[i][j], "different input to the view")
                seq.append(i * 4 + j)
            traces[name] = seq
        dataset[t] = {
            "periods": table,
            "order": [labels.index(q) for q in choices[t]["visit"]],
            "queries": traces,
        }
    tied = {int(k): v for k, v in results["census"]["fixed"]["tied_totals"].items()}
    return {
        "physical": False,
        "approved": False,
        "unit": "fs",
        "methods": list(labels),
        "tasks": tags,
        "byTask": dataset,
        "tied": sum(tied.values()),
        "range": [min(tied), max(tied)],
        "source": audit.identity(audit.DATA / "index.json"),
    }


def export(update):
    db = dataset()
    text = (
        "window.SVQueries="
        + json.dumps(db, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + ";\n"
    )
    file = HERE / "data.js"
    if update:
        file.write_text(text)
    audit.check(file.read_text() == text, "changed data")
    index = HERE / "index.html"
    html = index.read_text()
    for path in ("../research.css", "queries.css", "data.js", "replay.js"):
        html, n = re.subn(
            re.escape(path) + r"\?v=[a-f0-9]{12}",
            path + "?v=" + audit.identity(HERE / path)[:12],
            html,
        )
        audit.check(n == 1, "missing digest link")
    if update:
        index.write_text(html)
    audit.check(
        html == index.read_text() and "REVISION" not in html, "version mismatch"
    )
    print("Verified", len(db["tasks"]) * 5, "query sequences", audit.identity(file))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--update", action="store_true")
    export(cli.parse_args().update)
