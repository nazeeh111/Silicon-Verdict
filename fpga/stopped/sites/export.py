"""Make the self-contained register and shared logic explorer from archived bytes."""

import argparse
import base64
import json

from . import archive, comparison, diagnosis, responses, storage, transition
from .check import HERE, MODES, formatted, need, sha

VIEW = HERE / "view"
OUTPUT = HERE.parents[2] / "docs" / "shared" / "index.html"
PINS = {
    "columns.bin.gz": "d4a37f267e1281277f7d41c39955d14df7fd61e48dd1cebccd66e37530575ad0",
    "index.json": "80f3ab8a8e742f63c3e578f0e4f1627a194064151b6232e71952130f7f1220cb",
    "selection.json": "2920e7272df0e5ac2d62c6a75591496fd3575de62a9eaf8b46fb8a1c24fc6ad9",
    "four.json": "bfc6116b254719c598cdca3a6e350d2fb9e3529ef1247a9352ad2ac6d2c41fca",
    "exchange4.json": "728ef7dc31439bb20196557e1a93caf7cd24cc8f627419adcaba79142253fd56",
}


def samples(mode):
    trial = transition.Trial(mode, archive.read(mode))
    report = trial.report
    expected = json.loads((HERE / "results" / (mode + ".json")).read_bytes())
    need(sha(formatted(report)) == expected["network"], "upstream graph")
    statuses = {}
    for label in comparison.cases():
        raw = (comparison.STORE / mode / (label + ".txt")).read_bytes()
        summary = comparison.observed(mode, label, raw)
        held = [
            int(row[5:], 16)
            for row in raw.decode("ascii").splitlines()
            if row.startswith("HELD ")
        ]
        histories = [
            sum(((v >> i) & 1) << j for j, v in enumerate(held)) for i in range(144)
        ]
        need(len(held) == 20, "sample length")
        statuses[label] = {
            "bits": histories,
            "edges": summary["edges"],
            "unique": summary["identified"],
            "distinct": summary["distinct_among_64"],
        }
    logic = report["logic"]
    lanes = report["lanes"]
    fanin = {}
    for row in trial.mapping:
        item = lanes[row["address"] - 6]["data"]["bits"][row["bit"]]
        for k in item["nodes"]:
            fanin[k] = fanin.get(k, 0) | (1 << (row["address"] - 6))
    nodes = [
        [1 if logic[k][0] == "CARRY" else 0, *logic[k][1:], mask]
        for k, mask in sorted(fanin.items())
    ]
    need(
        all(1 <= x <= 11 and 1 <= y <= 15 and 0 <= z < 8 for _, x, y, z, _ in nodes),
        "map cropping",
    )
    proof = responses.analyze(mode, (responses.ROOT / (mode + ".bin")).read_bytes())
    need(
        formatted(proof) == (responses.ROOT / (mode + ".json")).read_bytes(),
        "serial table",
    )
    return {
        "history": statuses,
        "storage": [[e["x"], e["y"], e["slot"], e["index"]] for e in trial.mapping],
        "nodes": nodes,
        "roles": [v["role"] for v in lanes],
        "serial": [[row["word"], row["class"]] for row in proof["readouts"]],
        "netlist": sha(trial.source),
        "serialDigest": proof["sha256"],
    }


def payload():
    for file, pin in PINS.items():
        need(sha((storage.ROOT / file).read_bytes()) == pin, "unrecognized experiment")
    columns, assign, details = storage.open_store()
    verdict = diagnosis.analyze(columns, assign)
    need(
        formatted(verdict) == (storage.ROOT / "selection.json").read_bytes(),
        "wrong minimum",
    )
    table = {}
    for m in MODES:
        cases = details[m]["cases"]
        targets = [
            None
            if row["target"] is None
            else [
                *row["target"]["location"],
                row["target"]["addresses"],
                row["target"]["q"],
            ]
            for row in cases
        ]
        table[m] = {
            **samples(m),
            "targets": targets,
            "table": assign[m],
            "classes": verdict["classes"][m],
            "stats": [[c["wrong_lanes"][0], c["unanimous"]] for c in cases],
        }
    return {
        "images": table,
        "measured": False,
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "columnCount": len(columns),
        "rawDigest": sha(b"".join(columns)),
        "hashes": PINS,
        "columns": base64.b64encode(
            (storage.ROOT / "columns.bin.gz").read_bytes()
        ).decode("ascii"),
    }


def render():
    data = json.dumps(payload(), separators=(",", ":"), sort_keys=True)
    need("<" not in data, "unsafe payload")
    html = (VIEW / "page.html").read_text()
    for name, part in (
        ("DATA", data),
        ("STYLE", (VIEW / "style.css").read_text()),
        ("CORE", (VIEW / "logic.js").read_text()),
        ("TOOL", (VIEW / "page.js").read_text()),
    ):
        token = "@@" + name + "@@"
        need(html.count(token) == 1 and "</script" not in part, "template mismatch")
        html = html.replace(token, part.strip())
    return html.encode("utf-8")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    output = render()
    if args.write:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_bytes(output)
    need(output == OUTPUT.read_bytes(), "stale page")
    print(sha(output), len(output), "offline simulation explorer checked")


if __name__ == "__main__":
    main()
