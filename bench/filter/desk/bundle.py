"""Render a single portable page with published results and two Python readers."""

import argparse
import csv
import json
import sys
from fractions import Fraction as Q
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TARGET = ROOT / "docs/race/index.html"
sys.path.insert(0, str(HERE.parent / "guard"))
import sensitivity as data


def get(name):
    return (HERE / name).read_text(encoding="utf8")


def examples():
    raw = list(data.filters())
    stops = data.verify.read("stops.json")["tasks"]
    cases = {}

    def scaled(rows, unit):
        return data.HEADER + "".join(
            f"{m},{s},{w}," + (str(Q(v) * unit) if v else "") + "\n"
            for m, s, w, v in csv.reader(rows.splitlines()[1:])
        )

    for tag, key, body, fixed in raw:
        item = cases.setdefault(key, {"name": key.replace("-", ", "), "winner": fixed})
        item[tag] = scaled(body, Q(1, 1000))
        item["sequence"] = [[m, "s" + str(s)] for m, s, *_ in stops[key]["jobs"]]
    sets = {}
    for _, case, raw, _ in data.devices():
        sets[case] = scaled(raw, 10**9)
    return {
        "circuits": cases,
        "devices": sets,
        "weighted": get("../jobs.csv"),
        "matched": get("../guard/matched.csv"),
    }


def readers():
    return {
        "read_schedule.py": get("../read_schedule.py"),
        "guard/inspect_scale.py": get("../guard/inspect_scale.py"),
        "check.py": get("check.py"),
        "LICENSE": (ROOT / "LICENSE").read_text(),
        "NOTICE": (ROOT / "NOTICE").read_text(),
    }


def render():
    doc = get("desk.html")
    for key, val in {
        "style": get("desk.css"),
        "logo": get("mark.svg").strip(),
        "body": get("engine.cjs") + "\n" + get("packet.cjs") + "\n" + get("actions.js"),
        "examples": json.dumps(examples(), ensure_ascii=True, separators=(",", ":")),
        "readers": json.dumps(readers(), ensure_ascii=True, separators=(",", ":")),
    }.items():
        placeholder = "{{" + key + "}}"
        if (
            doc.count(placeholder) != 1
            or "</script" in val.lower()
            or "</style" in val.lower()
        ):
            raise ValueError("invalid template member " + key)
        doc = doc.replace(placeholder, val)
    if "http://localhost" in doc:
        raise ValueError("unfinished document")
    return doc.encode("utf8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--build", action="store_true")
    options = cli.parse_args()
    raw = render()
    if options.build:
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        if not TARGET.exists() or TARGET.read_bytes() != raw:
            TARGET.write_bytes(raw)
    if TARGET.read_bytes() != raw:
        raise ValueError("rebuild docs/race/index.html using --build")
    print("Verified the offline timing planner.", len(raw), "bytes")
