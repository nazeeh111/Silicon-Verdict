"""Verify every archived stopped-clock observation with the Python standard library."""

import argparse
import gzip
import json
from itertools import combinations

from firmware import tile_capture
from manufacturing.records import formatted

from . import read
from .read import HERE, digest, require

ROOT = HERE / "records"
PREFIX = "audit/carryline-reports/"
STAGE = "tile-stopped"
SOURCE = "a2b6ef72ba9cfc00bab6eac475dabe58daa4d5e9"
PINS = {
    "carrytile": {
        "run": "50696724883",
        "commit": "c2111605bc68f63ee064f34107b0a6395e782a3f",
        "manifest_sha256": "cba988c314f7f0750d4d7a044b49ba7c63e7463999162bfcb572e91dc664f40f",
    },
    "carryrace": {
        "run": "50696732165",
        "commit": "ead95abf65b58077415d52ec556cfceaf3489fd2",
        "manifest_sha256": "b6c44ee562b7e1516e837880e4ff85e94debb9e2222eee32f9dacebcf379b88b",
    },
    "carrybase": {
        "run": "50696737408",
        "commit": "c05938dfd12951148fc1c1c227f46d1f944b9d46",
        "manifest_sha256": "dfaf6d7db2badabaa9866152d9d62a841c030419a768da3c26cbf2a003cd3dc6",
    },
}


def keys(pair):
    for mode in read.GROUPS[pair]:
        yield mode + ".json"
        for model in read.MODELS:
            yield f"{mode}-{model}.bin"


def check_receipt(proof, pair):
    pin = PINS[pair]
    manifest = proof["manifest"]
    require(
        proof["pin"] == pin
        and proof["approved"] is proof["physical"] is False
        and digest(formatted(manifest)) == pin["manifest_sha256"]
        and manifest["head_sha"] == SOURCE
        and manifest["run_attempt"] == 1
        and manifest["conclusion"] == "success"
        and manifest["artifacts"][0]["name"] == f"audit-{STAGE}-{SOURCE}"
        and manifest["html_url"].endswith("/actions/runs/" + pin["run"])
        and set(manifest["files"]) == {PREFIX + k for k in keys(pair)},
        "wrong stopped run",
    )
    return manifest["files"]


def decode_record(mode, body, raw, expected, inputs):
    require(digest(body) == expected[PREFIX + mode + ".json"], "different model log")
    doc = json.loads(body)
    require(
        doc["schema"] == "sv-stopped-tile-v1"
        and doc["decision"] == "HOLD"
        and doc["mode"] == mode
        and doc["approved"] is doc["physical"] is False
        and doc["plan"] == read.PLAN
        and doc["registration"] == read.REGISTRATION
        and set(doc["views"]) == set(read.MODELS),
        "model description",
    )
    for model, meta in doc["views"].items():
        name = PREFIX + f"{mode}-{model}.bin"
        require(
            digest(raw) == expected[name] == meta["answer"]
            and len(raw) == meta["bytes"]
            and all(meta["sha256"][k] == v for k, v in inputs.items())
            and all(meta["logs"][k]["return"] == 0 for k in ("compile", "run")),
            "different stopped observation",
        )
    views = doc["views"]
    require(
        views["alias"]["sha256"]["chip.v"] == views["cells"]["sha256"]["chip.v"]
        and views["routed"]["sha256"]["chip.v"] != views["alias"]["sha256"]["chip.v"],
        "source models",
    )
    return doc


def independent_minimum(raw, finding):
    """Project each candidate directly, with a second test of diagnostic sufficiency."""
    columns = [(a,) for a in range(27)] + list(combinations(range(27), 2))
    for i in range(792):
        banks = [raw[j + 54 : j + 81] for j in range(540 * i, 540 * i + 540, 108)]
        columns = [
            cols
            for cols in columns
            if len({tuple(bank[a] for a in cols) for bank in banks}) == 5
        ]
    passing = [tuple(int(x, 16) for x in pair) for pair in finding["working_pairs"]]
    require(
        not finding["working_singles"] and columns == passing,
        "minimum byte disagreement",
    )
    require(
        set(finding["single_failures"]) == {f"{j:02X}" for j in range(27)},
        "missing witness",
    )
    for addr, (i, x, y, value) in finding["single_failures"].items():
        require(
            x != y
            and all(
                read.record(raw, i, h)[54 + int(addr, 16)] == value for h in (x, y)
            ),
            "counterexample",
        )


def check(root=ROOT):
    require(digest((HERE / "plan.md").read_bytes()) == read.PLAN, "different plan")
    inputs = {
        "steps.hex": digest(tile_capture.schedule()),
        "stopped.sv": digest((HERE / "stopped.sv").read_bytes()),
    }
    data = gzip.decompress((root / "banks.bin.gz").read_bytes())
    counts = 0
    for pair, modes in read.GROUPS.items():
        proof = json.loads((root / (pair + "-archive.json")).read_bytes())
        expected = check_receipt(proof, pair)
        for mode in modes:
            doc = decode_record(
                mode, (root / (mode + ".json")).read_bytes(), data, expected, inputs
            )
            counts += len(doc["views"])
    require(counts == 18, "missing models")
    # All 18 raw digests have now matched this exact byte string.
    report = read.analyze(data)
    independent_minimum(data, report["byte_test"])
    require(
        (root / "findings.json").read_bytes() == formatted(report), "different results"
    )
    return report, data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--index", type=int, choices=range(792), metavar="0..791")
    args = p.parse_args()
    report, data = check()
    print("Verified 18 functional simulations. No physical measurements.")
    print(json.dumps(read.brief(report), indent=2))
    if args.index is not None:
        print("history       Q0       Q1       ref  token count status")
        for h in read.HISTORIES:
            raw = read.record(data, args.index, h)
            _, post = tile_capture.banks(raw)
            decoded = tile_capture.inspect(post)
            left, right = decoded["lane"]
            print(
                f"{h:12}  {left:08x} {right:08x} {decoded['reference']:04x} "
                f"{decoded['token']:02x}    {decoded['extra']:02x}    {decoded['status']:02x}"
            )


if __name__ == "__main__":
    main()
