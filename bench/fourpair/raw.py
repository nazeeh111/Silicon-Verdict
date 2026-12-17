"""Trace every printed cost back to the frozen lane files, without the study code."""

import csv
import itertools
import json
from pathlib import Path

from asic.fourway import independent as original
from firmware.fourway import POSITIONS

from ..model import require, sha

HOME = Path(__file__).resolve().parent / "estimates"
NAMES = ("direct", "signed", "binary", "skew")
MODES = ("four", "exchange4")


def grid():
    files = {name: (original.HERE / name).read_bytes() for name in original.INPUTS}
    raw = original.read(files, "support.json.gz")
    target = original.read(files, "outcome.json")["layouts"]
    archive = {
        k: original.read(files, f"queries/{k}/{k}-result.json")["answers"]
        for k in MODES
    }
    known = {m: set() for m in MODES}
    table = {}
    for r in raw["rows"]:
        word, bit = r["word"], r["bit"]
        key = f"w{word:05d}-{bit}"
        require(
            key not in table and word == 256 * r["states"][0] + r["a"],
            "probe identifier",
        )
        cases = {}
        for m in MODES:
            require(
                [NAMES[i] for i in POSITIONS[m]] == original.LAYOUTS[m],
                "firmware assignment",
            )
            for v in original.CORNERS:
                values = []
                for lane in range(6, 14):
                    source = raw["paths"][m][r["links"][m][lane - 6]]
                    require(
                        source["output"] == bit and source["lane"] == lane,
                        "changed lane",
                    )
                    key_id = source["scripts"][v]
                    entry = archive[m][key_id]
                    known[m].add(key_id)
                    require(
                        entry["status"] == "exact" and type(entry["period_fs"]) is int,
                        "unresolved witness",
                    )
                    values.append(entry["period_fs"])
                cases[m, v] = tuple(values)
        table[key] = cases
    require(
        len(table) == 818 and all(known[m] == archive[m].keys() for m in MODES),
        "unmatched source",
    )
    return target, table


def verify():
    target, table = grid()
    file = HOME / "probes.csv"
    meta = json.loads((HOME / "summary.json").read_bytes())
    require(
        sha(file) == meta["rows_sha256"] and meta["physical"] is False, "changed rows"
    )
    pending = set(itertools.product(["static", *table], original.CORNERS))
    with file.open(newline="") as stream:
        for row in csv.DictReader(stream):
            probe, view = row["case"], row["corner"]
            pending.remove((probe, view))
            directions = []
            for m in MODES:
                static = target[m]["static"][view]["worst_fs"]
                if probe == "static":
                    costs = static
                else:
                    vec = table[probe][m, view]
                    costs = {
                        label: max(
                            v
                            for v, address in zip(vec, POSITIONS[m], strict=True)
                            if j == address
                        )
                        for j, label in enumerate(NAMES)
                    }
                require(
                    all(int(row[f"{m}_{n}_fs"]) == costs[n] for n in NAMES),
                    "different period",
                )
                order = sorted(NAMES, key=costs.get)
                require(
                    len(set(costs.values())) == 4
                    and costs[order[0]] < costs[order[1]]
                    and row["leader_" + m] == order[0],
                    "wrong leader",
                )
                directions.append(order)
            expected = sum(
                directions[1].index(first) > directions[1].index(second)
                for first, second in itertools.combinations(directions[0], 2)
            )
            require(
                row["ties"] == "0" and int(row["changes"]) == expected,
                "wrong reversal count",
            )
    require(not pending, "missing query")
    print(
        "Rechecked 2,457 nominal orders and 19,656 program costs from frozen lanes and firmware assignments"
    )


if __name__ == "__main__":
    verify()
