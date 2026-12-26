"""After unblinding, vary the pair population without resampling any pair.

Never modify the registered loss or menu. In each sensitivity analysis use
the first source in published order for a repeated implementation, then keep
the original sampling label of each *surviving* source pair.
"""

import argparse
import csv
import io
import json
import zlib
from collections import Counter
from itertools import combinations

from ..program import canonical
from . import audit, fanout
from .certificate import check

BASE = audit.HERE / "records"
TARGET = BASE / "pair-review.json"


def panels():
    screen = audit.reports(BASE, ["map-" + s for s in "abcd"])
    fan = fanout.verify()
    times = {
        j: [int(r[c]) for c in audit.COLUMNS]
        for (j,), r in audit.table(BASE / "timing.csv", "job").items()
    }
    cases = json.loads((audit.HERE / "predictions.json").read_bytes())["tasks"]
    entries = csv.DictReader(
        io.StringIO(
            zlib.decompress((BASE / "pairs.csv.z").read_bytes()).decode("ascii")
        )
    )
    rows = {(row["a"], row["b"]): row for row in entries}
    check(len(rows) == 2880, "pair inventory")
    primary = json.loads((BASE / "summary.json").read_bytes())
    data = {}
    for mode in ("all", "clean", "map", "clean-map"):
        groups = {
            k: Counter(pairs=0, reversals=0, ties=0, wide=0)
            for k in ("all", "reference", "stress", "other")
        }
        size = 0
        wide = []
        for case in cases.values():
            menu = {}
            for j in case["jobs"]:
                if "clean" in mode and j in fan:
                    continue
                key = screen[j]["map"] if "map" in mode else j
                prior = menu.setdefault(key, j)
                check(
                    times[prior] == times[j]
                    and screen[j]["ideal"]["period_fs"]
                    == screen[prior]["ideal"]["period_fs"],
                    "map alias timing differs",
                )
            size += len(menu)
            for a, b in combinations(sorted(menu.values()), 2):
                row = rows[a, b]
                mapped = (
                    screen[a]["ideal"]["period_fs"] - screen[b]["ideal"]["period_fs"]
                )
                final = max(times[a][:2]) - max(times[b][:2])
                check(
                    mapped == int(row["mapped_fs"])
                    and final == int(row["typical_slower_side_fs"]),
                    "pair timing",
                )
                flip = mapped * final < 0
                large = flip and min(abs(mapped), abs(final)) > 50000
                if large:
                    wide.append([a, b])
                for k in ("all", row["sample"]):
                    groups[k].update(
                        pairs=1,
                        reversals=int(flip),
                        ties=int(mapped * final == 0),
                        wide=int(large),
                    )
        check(
            sum(groups[k]["pairs"] for k in ("reference", "stress", "other"))
            == groups["all"]["pairs"],
            "overlap",
        )
        data[mode] = {"sources": size, "pairs": groups, "wide": wide}
    for key, group in data["all"]["pairs"].items():
        src = primary["pairs"][key]
        check(
            group
            == {
                "pairs": src["pairs"],
                "reversals": src["reversal"],
                "wide": src["both_over_50ps"],
                "ties": src["tie"],
            },
            "registered result",
        )
    changes = []
    for label, case in cases.items():
        a, b = (case["votes"][k]["chosen"] for k in ("mapped", "fitted"))
        if a == b:
            continue
        differences = [x - y for x, y in zip(times[a], times[b], strict=True)]
        changes.append(
            {
                "task": label,
                "mapped_minus_fitted_fs": differences,
                "mapped": a,
                "fitted": b,
                "winner": "mapped"
                if max(differences) < 0
                else "fitted"
                if min(differences) > 0
                else "mixed",
            }
        )
    return {
        "schema": "sv-fir-pair-review-1",
        "posthoc": True,
        "physical": False,
        "approved": False,
        "panels": data,
        "changes": changes,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    doc = panels()
    buf = canonical(doc)
    if p.parse_args().record and not TARGET.exists():
        with TARGET.open("xb") as f:
            f.write(buf)
    check(TARGET.read_bytes() == buf, "different exclusions")
    for k, x in doc["panels"].items():
        print(k, x["sources"], dict(x["pairs"]["all"]), x["wide"])
    print(Counter(t["winner"] for t in doc["changes"]))


if __name__ == "__main__":
    main()
