"""Bind real observations, selections and replay recipes before target placement."""

import argparse
import json
import zlib
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import evidence, issue, recount, selector

HERE = issue.HERE
PREP = HERE / "inputs.json.z"
FORECAST = HERE / "predictions.json"
BASIS = "57de171f36b0000bbcaca9ce5aedbee982b7b4628905a84954c90cecdb5e926b"
LOCK = "de6b6fe4767a60c4037536956075e2250ba77784140b7f9361f137ec60a1292c"

RECIPE = (
    "blocks.py",
    "model.py",
    "issue.py",
    "protocol.md",
    "analysis.md",
    "eda.py",
    "inspect_run.py",
    "sizes.json",
    "design.sdc",
    "route.tcl",
    "read.tcl",
    "ticks.py",
    "selector.py",
    "recount.py",
    "../portability/flow.py",
)


def recipe():
    return {name: digest((HERE / name).read_bytes()) for name in RECIPE}


def document(path, limit=32000000):
    z = zlib.decompressobj()
    body = z.decompress(path.read_bytes(), limit + 1)
    require(
        len(body) <= limit and z.eof and not z.unused_data and not z.unconsumed_tail,
        "size or trailer",
    )
    return body


def collect(directory, board, placed=False):
    cases = {}
    for k, g in board["tasks"].items():
        prior = g["population"] == "prior"
        if placed and prior:
            continue
        phase = "evaluate" if placed else "prior" if prior else "new"
        raw = (directory / (phase + "-" + k + ".json")).read_bytes()
        item = json.loads(raw)
        require(
            item["case"] == k and item["phase"] == phase and formatted(item) == raw,
            "input mixup",
        )
        cases[k] = item
    validate(cases, board, placed)
    return cases


def validate(cases, board, placed):
    subjects = {
        k for k, v in board["tasks"].items() if not placed or v["population"] != "prior"
    }
    require(set(cases) == subjects, "unmatched cases")
    for value in ("run", "git", "manifest", "artifact"):
        require(
            len({doc["basis"][value] for doc in cases.values()}) == len(cases),
            "reused evidence",
        )
    for tag, d in cases.items():
        group = board["tasks"][tag]
        prior = group["population"] == "prior"
        require(
            d["case"] == tag
            and d["phase"] == ("evaluate" if placed else "prior" if prior else "new"),
            "evidence phase",
        )
        count = group["unique"]
        require(
            d["basis"]["records"] == count * (3 if prior else 2)
            and d["basis"]["start"] <= d["basis"]["finish"],
            "incomplete run",
        )
        require(set(d["results"]) == set(selector.members(group)), "missing method")
        for m, t in d["results"].items():
            require(
                t["source"] == group["decisions"][m]["task"]["sha256"],
                "different implementation",
            )
            fields = {"source", "ideal"}
            if placed or prior:
                fields.add("layouts")
                require(set(t["layouts"]) == {"left", "right"}, "missing mirror")
                for a in t["layouts"].values():
                    require(set(a["timing"]) == {"tt", "ff", "ss"}, "incomplete views")
                    require(
                        all(
                            v["paths_each"] == group["width"]
                            for v in a["timing"].values()
                        ),
                        "endpoint census",
                    )
            if not placed:
                fields.add("fpga")
                require(
                    set(t["fpga"]["seeds_khz_lc"]) == {"11", "29", "47"}, "missing seed"
                )
            require(
                set(t) == fields and set(t["ideal"]["ideal"]) == {"tt", "ff", "ss"},
                "wrong observation set",
            )


def replay(cases, fetch=False):
    for tag, d in sorted(cases.items()):
        point = d["basis"]
        other = evidence.inventory(tag, d["phase"], (point["run"], point["git"]), fetch)
        require(formatted(d) == formatted(other), "report reread mismatch " + tag)
        print(tag, d["phase"], point["run"], evidence.stats(other), flush=True)


def forecast(board, records):
    validate(records, board, False)
    doc = selector.freeze(board, records)
    doc["independent_check"] = recount.check(board, records, doc)
    doc["recipe"] = recipe()
    doc["record_sources"] = {k: d["basis"] for k, d in records.items()}
    return doc


def read(raw=False, fetch=False):
    require(BASIS and LOCK, "predictions unavailable")
    board = issue.read()
    data = document(PREP)
    plan = FORECAST.read_bytes()
    require(
        digest(data) == BASIS and digest(plan) == LOCK,
        "changed predictions or evidence",
    )
    records = json.loads(data)
    require(formatted(records) == data, "noncanonical inputs")
    if raw:
        replay(records, fetch)
    predicted = forecast(board, records)
    require(formatted(predicted) == plan, "forecast not reproduced")
    return records, predicted


def create(directory):
    require(
        BASIS is None and LOCK is None and not PREP.exists() and not FORECAST.exists(),
        "closed",
    )
    board = issue.read()
    inputs = collect(directory, board)
    data = formatted(inputs)
    pred = forecast(board, inputs)
    body = formatted(pred)
    with PREP.open("xb") as f:
        f.write(zlib.compress(data, 9))
    require(data == document(PREP), "compression")
    with FORECAST.open("xb") as f:
        f.write(body)
    print("BASIS", digest(data), "LOCK", digest(body))
    return inputs, pred


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", type=Path)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    a = cli.parse_args()
    ins, report = create(a.create) if a.create else read(a.raw or a.fetch, a.fetch)
    print(
        len(ins),
        "tasks in basis",
        len(report["tasks"]),
        "prospective",
        "penalty",
        report["model"]["penalty"],
    )
