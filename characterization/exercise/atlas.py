"""Generate the offline path inspector and validate the join of the public receipts."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WEB = ROOT / "docs/exercise/data.js"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def validated():
    def read(name):
        return json.loads((HERE / name).read_bytes())

    def digest(name):
        return hashlib.sha256((HERE / name).read_bytes()).hexdigest()

    def paths(name):
        with (HERE / name).open() as stream:
            return list(csv.DictReader(stream))

    report = read("summary.json")
    comparisons = read("all-pairs.json")
    gates = read("gates.json")
    baseline = paths("paths.csv")
    unrestricted = paths("all-pairs.csv")
    check(
        report["physical"] is False
        and comparisons["physical"] is False
        and gates["hardware"] is False,
        "incorrect evidence type",
    )
    check(
        digest("paths.csv")
        == report["paths_sha256"]
        == gates["paths_sha256"]
        == comparisons["prior_sha256"]
        and digest("all-pairs.csv") == comparisons["csv_sha256"],
        "broken source binding",
    )

    def identity(row):
        return (row["layout"], row["corner"], int(row["lane"]), int(row["output_bit"]))

    free = {identity(x): x for x in unrestricted}
    check(
        len(free) == len(unrestricted) == len(baseline) == 2304, "incomplete evidence"
    )
    extra = read("supplement.json")
    check(extra["paths_sha256"] == digest("paths.csv"), "supplement drift")
    added = extra["single"]["added_hex"]
    tests = {
        identity(r): added[slots[0]]
        for r, slots in zip(
            extra["targets"], extra["single"]["target_to_slots"], strict=True
        )
    }
    check(len(tests) == 20 and len(added) == 4, "supplement population changed")
    grid = {}
    for name, x in report["results"].items():
        summary = comparisons["layouts"][name]
        check(
            x["limiting"] == summary["limiting"] == 36,
            "changed number of limiting paths",
        )
        check(
            gates["results"][name]["deliberate_polarity_fault"] == "detected",
            "fault survived",
        )
        grid[name] = {
            "excluded": bool(x["faults"]),
            "static": x["static_25ps"],
            "retained": summary["levels"]["robust"]["contrasts_25ps"],
            "views": {v: [None] * 96 for v in ("ff", "tt", "ss")},
        }
    for row in baseline:
        name, c, lane, bit = identity(row)
        other = free.pop(identity(row))
        check(2 <= lane <= 13 and 0 <= bit < 8, "out of range")
        check(all(row[k] == other[k] for k in ("endpoint", "limiting")), "path changed")
        states = [int(other[k]) for k in ("direction", "settled", "robust")]
        check(
            states[0] >= states[1] >= states[2]
            and states[2] == bool(row["single_witness"])
            and (not row["common_witness"] or states[2]),
            "inconsistent coverage",
        )
        add = tests.get(identity(row), "")
        if add:
            check(
                row["single_witness"] == add
                and row["limiting"] == "1"
                and not row["common_witness"],
                "supplement changed",
            )
        target = grid[name]["views"][c]
        index = (lane - 2) * 8 + bit
        check(target[index] is None, "duplicate path")
        target[index] = [
            int(row["required_fs"]),
            int(row["limiting"]),
            int(row["source_bit"]),
            row["edge_bits"],
            row["startpoint"],
            row["endpoint"],
            int(row["common_robust"]),
            int(row["single_robust"]),
            row["common_witness"],
            row["single_witness"],
            sum(states),
            row["requery"],
            add,
        ]
    check(not free, "unmatched data")
    for name, t in grid.items():
        rows = [r for group in t["views"].values() for r in group]
        for method, column in [("common", 6), ("single", 7)]:
            truth = report["results"][name][method]
            check(
                sum(bool(row[column]) for row in rows) == truth["all"]
                and sum(bool(row[column]) and row[1] for row in rows)
                == truth["limiting"],
                "published counts changed",
            )
        check(not t["retained"], "review summary text for a newly surviving contrast")
    return grid


def render():
    return (
        "window.SV_EXERCISE="
        + json.dumps(validated(), sort_keys=True, separators=(",", ":"))
        + ";\n"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    data = render()
    if p.parse_args().check:
        check(WEB.read_text() == data, "rebuild the path inspector")
    else:
        WEB.parent.mkdir(exist_ok=True, parents=True)
        WEB.write_text(data)
    print("Verified 2304 path records in 24 views")
