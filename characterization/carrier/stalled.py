"""Trace the first nine full-bank attempts in the current recording series."""

import argparse
import json
import re

from characterization.transient import integrity, journal
from manufacturing.records import REPOSITORY, digest, formatted, require, tree

from . import recording

SOURCE = recording.HOME / "aborted" / "sparse.json"
PIN = "e51c487038d666ee77b56cff50fa1e53e99b70e123ea2ef84a1e13c84fc24aef"


def incomplete(name, row, raw=False, fetch=False):
    pin = row["pin"]
    m = row["manifest"]
    require(
        re.fullmatch("[a-f0-9]{40}", pin["commit"])
        and m["path"] == ".github/workflows/reproduce.yml"
        and m["conclusion"] == "failure"
        and m["run_attempt"] == 1
        and m["html_url"] == REPOSITORY + "/actions/runs/" + pin["run"]
        and m["artifacts"][0]["name"] == "audit-transient-joint-" + m["head_sha"]
        and row["physical"] is row["approved"] is False
        and row["outcome"] is None,
        "a stopped run cannot be scored",
    )
    inventory = integrity.bind(row)
    records = row["records"]
    require(
        {k: digest(formatted(v)) for k, v in records.items()}
        == {k: v for k, v in inventory.items() if k != "pilot.json"},
        "interrupted content changed",
    )
    if raw or fetch:
        product = tree(pin["commit"], fetch)
        meta = product.pop("manifest.json")
        product.pop("README.md")
        require(
            digest(meta) == pin["manifest_sha256"]
            and json.loads(meta) == m
            and {k: digest(v) for k, v in product.items()} == m["files"],
            "changed failure record",
        )
    if not records:
        return "unknown"
    file = "partial-" + name + ".json"
    require(
        file in records and records.keys() <= {file, "timeout-" + name + ".json"},
        "interruption inventory",
    )
    entry = records[file]
    state = entry["snapshot"]
    calls = journal.interrupted(state)
    require(
        state["study"] == name
        and state["groups"] == [[name]]
        and not state["schedule_complete"]
        and calls == entry["inventory"]
        and calls["calls"][name]["state"] == "failed"
        and calls["decision"] == "withheld",
        "incorrect journal",
    )
    return calls["calls"][name]["reason"]


def verify(raw=False, fetch=False):
    require(digest(SOURCE.read_bytes()) == PIN, "failure list changed")
    rows = json.loads(SOURCE.read_bytes())
    require(
        set(rows) == {k for k, v in recording.table().items() if v["size"] == "bank"}
        and len({r["pin"]["run"] for r in rows.values()}) == 9,
        "interrupted schedule",
    )
    for k, r in sorted(rows.items()):
        expected = (
            "unknown"
            if k in {"joint-tt-bank-guard", "joint-tt-bank-probe"}
            else "solver_timeout"
        )
        require(incomplete(k, r, raw, fetch) == expected, "changed disposition")
        print(k, r["pin"]["run"], expected, "withheld")
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--raw", action="store_true")
    a = cli.parse_args()
    verify(a.raw, a.fetch)
