"""Publish a portable two-intervention explorer from the recorded columns."""

import argparse
import base64
import csv
import json
from pathlib import Path

from ..check import need, sha
from . import minimum, prefix

HERE = Path(__file__).resolve().parent
DEST = HERE.parents[3] / "docs" / "two-faults" / "index.html"
LAYOUT = HERE / "view"
NAMES = ("four", "exchange4")
COLUMNS = ("wrong", "unanimous", "both_miss", "cancel")
SAMPLES = ("both_miss", "direct_miss", "missed", "at_probe")


def image(mode):
    root = HERE / "recordings" / mode
    ledger = minimum.record()
    facts = json.loads(minimum.pinned("transfer/outcomes.json", ledger["scores"]))[
        "results"
    ][mode]
    image = minimum.Image(mode)
    tab = json.loads((root / "index.json").read_bytes())
    rows = list(
        csv.DictReader(
            minimum.pinned("transfer/" + mode + ".csv", facts["table"])
            .decode("ascii")
            .splitlines()
        )
    )
    need(
        len(rows) == 820 and facts["samples"] == minimum.STREAM[mode], "wrong recording"
    )
    cells = []
    for i, r in enumerate(rows, 43):
        need(
            int(r["case"]) == i
            and (int(r["left"]), int(r["right"])) == image.labels[i],
            "pair label",
        )
        cells.append([int(r[name]) for name in COLUMNS])
    for j, k in enumerate(COLUMNS):
        need(sum(r[j] for r in cells) == facts["exposures"][k], "wrong totals")
    examples = {}
    for k in SAMPLES:
        w = facts["witnesses"][k]
        j = image.labels.index(tuple(w["sites"]))
        index = w["input"]
        need(image.values(j, index) == bytes(w["observed"]), "missing witness")
        examples[k] = [j, index]
    raw = (root / "columns.bin.gz").read_bytes()
    sites = json.loads((HERE.parent / "inversions" / (mode + ".json")).read_bytes())[
        "cases"
    ]
    locations = [v["target"]["location"] for v in sites[1:42]]
    need(
        len(locations) == len({tuple(site) for site in locations}) == 41,
        "duplicate gate",
    )
    return {
        "columns": tab["columns"],
        "map": tab["rows"],
        "codes": image.groups,
        "compressed": base64.b64encode(raw).decode("ascii"),
        "digest": tab["gzip"],
        "labels": locations,
        "samples": minimum.STREAM[mode],
        "statistics": cells,
        "examples": examples,
        "totals": {k: facts["exposures"][k] for k in COLUMNS},
    }


def payload():
    short = minimum.record()
    plan = prefix.book()
    return {
        "designs": {m: image(m) for m in NAMES},
        "decision": "HOLD",
        "hardware": False,
        "study": "3fdb20e92d82fb51d8c7163c411c9c8f90ed51f3",
        "plans": {n: plan[n] for n in ("detect", "diagnose", "repeat")},
        "twelve": short["diagnosis_multicover"][1]["inputs"],
        "minimum": minimum.REPORT,
        "order": prefix.PIN,
    }


def render():
    buf = json.dumps(payload(), separators=(",", ":"), sort_keys=True)
    need("<" not in buf, "unexpected data markup")
    page = (LAYOUT / "index.html").read_text()
    for k, v in (
        ("BASE", buf),
        ("STYLE", (LAYOUT / "lab.css").read_text()),
        ("TEST", (LAYOUT / "core.js").read_text()),
        ("APP", (LAYOUT / "display.js").read_text()),
    ):
        name = "@@" + k + "@@"
        need(
            page.count(name) == 1 and "</script" not in v.lower(),
            "invalid script boundary",
        )
        page = page.replace(name, v.strip())
    return page.encode("utf-8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    content = render()
    if args.write:
        DEST.parent.mkdir(parents=True, exist_ok=True)
        DEST.write_bytes(content)
    need(content == DEST.read_bytes(), "stale diagnostic page")
    print(len(content), sha(content), "standalone digital explorer")
