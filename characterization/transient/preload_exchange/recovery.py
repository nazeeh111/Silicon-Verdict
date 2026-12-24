"""Check replacement transients against the console summaries of the expired runs.

The ledger preserves the summarized endpoints from the original solver logs.
Only the replacements are used for full waveform analysis.
"""

import json
from pathlib import Path

from manufacturing.records import digest, require

from . import evidence, independent

ROOT = Path(__file__).resolve().parent
FILE = ROOT / "first-executions.json"
PRODUCER = "2ea95df7e14b4a5cb6af379f9e93ca250919128f"


def reference():
    body = FILE.read_bytes()
    require(
        digest(body)
        == "cc2c7312cf186f80d4deb981794c9ca26c060eef3518f195bbe6d793669ccc6d",
        "first execution ledger changed",
    )
    doc = json.loads(body)
    require(
        doc["source"] == PRODUCER
        and doc["approved"] is doc["physical"] is False
        and doc["archive_attempt"] == 51586477108,
        "provenance",
    )
    rows = doc["records"]
    require(set(rows) == {f"{m}-{c}" for m, c in evidence.VIEWS[1:]}, "missing run")
    for mode, corner in evidence.VIEWS[1:]:
        old = rows[mode + "-" + corner]
        require(
            (old["layout"], old["corner"]) == (mode, corner)
            and set(old["cases"]) == set(evidence.cases(mode, corner))
            and all(
                len(r["delay_fs"]) == 6 and type(r["fallback"]) is bool
                for r in old["cases"].values()
            ),
            "missing endpoint",
        )
    return rows


def compare(item):
    mode, corner = item["mode"], item["corner"]
    old = reference()[mode + "-" + corner]
    require(
        old["run"] != int(item["receipt"]["pin"]["run"]),
        "need an independent repetition",
    )
    checks = {}
    for tag, before in old["cases"].items():
        data = item["observations"][tag]
        summary = data["summary"]
        times = [
            summary["endpoints"][str(bit)]["last_delay_fs"] for bit in independent.PINS
        ]
        checks[tag] = {
            "same_request": before["deck"] == data["input_sha256"],
            "same_samples": before["samples"] == summary["rows"],
            "same_startup": before["fallback"] == bool(data["solver_messages"]),
            "delay_change_fs": [
                b - a for a, b in zip(before["delay_fs"], times, strict=True)
            ],
        }
    return checks


if __name__ == "__main__":
    for m, c in evidence.VIEWS[1:]:
        result = compare(evidence.load(m, c))
        for tag, row in result.items():
            require(
                row["same_request"]
                and row["same_samples"]
                and row["same_startup"]
                and not any(row["delay_change_fs"]),
                "different reproduced summary " + tag,
            )
        print(m, c, len(result), "matching decks and summaries")
