"""Recalculate the path decision from the small checked-in tables without EDA tools."""

import csv
import json
from collections import Counter
from itertools import chain

from manufacturing.comparison import ARMS

from .atlas import HERE, validated
from .model import vector
from .polarity import LABELS, SOURCE, VIEW, require, sha
from .supplement import order_screen, read_tables, restricted


def read(name):
    return json.loads((HERE / name).read_bytes())


def verify():
    grid = validated()
    targets, common, rows = read_tables()
    records = {k: json.loads((SOURCE / f"{k}.json").read_bytes()) for k in LABELS}
    with (HERE / "all-pairs.csv").open() as s:
        free = {(r["layout"], r["corner"], r["endpoint"]): r for r in csv.DictReader(s)}
    total = Counter()
    all_pairs = read("all-pairs.json")
    for k in LABELS:
        claims = all_pairs["layouts"][k]
        limit = []
        for c in VIEW:
            for i in range(2, 14):
                group = [
                    r
                    for r in rows
                    if (r["layout"], r["corner"], int(r["lane"])) == (k, c, i)
                ]
                limiters = [r for r in group if int(r["limiting"])]
                wanted = round(
                    records[k]["timing"][c]["held"]["paths_ps"][f"capture_{i:02d}"][
                        "max"
                    ]
                    * 1000
                )
                require(
                    len(group) == 8
                    and len(limiters) == 1
                    and max(int(r["required_fs"]) for r in group)
                    == int(limiters[0]["required_fs"])
                    == wanted,
                    "endpoint mismatch",
                )
                limit.extend(limiters)
        require(len(limit) == 36 and len(grid[k]["views"]) == 3, "incomplete layout")
        cases = [r for r in rows if r["layout"] == k]
        for metric in ("direction", "settled", "robust"):

            def matches(r, level=metric):
                return int(free[r["layout"], r["corner"], r["endpoint"]][level])

            path_count = sum(map(matches, cases))
            limit_count = sum(map(matches, limit))
            prior = common[k]["static_25ps"]
            eligible = [
                a
                for a in prior
                if all(matches(r) for r in limit if int(r["lane"]) in ARMS[a])
            ]
            require(
                claims["levels"][metric]
                == {
                    "paths": path_count,
                    "limiting": limit_count,
                    "contrasts_25ps": eligible,
                },
                "wrong solver count",
            )
            total[metric] += limit_count
            total[metric + "_comparisons"] += len(eligible)
        total["static"] += len(prior)
        if not common[k]["faults"]:
            total["admissible"] += len(limit)
            total["supported"] += common[k]["single"]["limiting"]
            total["frozen"] += common[k]["common"]["limiting"]
        require(
            claims["queries_per_solver"] == 876 and not claims["new_witnesses"],
            "unexpected solver domain",
        )

    extra = read("supplement.json")
    bits, slots = restricted(targets)
    require(
        extra["single_lower_bound_distinct_bits"] == bits and len(bits) == 4,
        "wrong lower bound",
    )
    require(
        extra["physical"] is False
        and extra["authorized_for_testing"] is False
        and extra["paths_sha256"] == sha((HERE / "paths.csv").read_bytes()),
        "supplement domain",
    )
    require(
        extra["targets"]
        == [
            {k: t[k] for k in ("layout", "corner", "lane", "output_bit", "endpoint")}
            for t in targets
        ],
        "different supplement targets",
    )
    for domain in ("arbitrary", "single"):
        additions = extra[domain]["added_hex"]
        require(
            sorted(additions) == sorted(bytes(vector(pair)).hex() for pair in slots),
            "different addition",
        )
        for row, indices in zip(targets, extra[domain]["target_to_slots"], strict=True):
            require(
                [additions[i] for i in indices] == [row["single_witness"]],
                "wrong extra witness",
            )
    require(
        [(q["slots"], q["satisfiable"]) for q in extra["unrestricted_checks"]]
        == [(1, False), (2, False), (3, False), (4, True)],
        "unexpected SAT frontier",
    )
    require(
        json.loads(json.dumps(order_screen(common, rows, records)))
        == extra["partial_order"],
        "wrong partial-order result",
    )
    receipts = read("gates.json")["results"]
    for g in chain(receipts.values(), extra["gates"].values()):
        require(
            g["vectors"] * 48 == g["value_checks"]
            and g["deliberate_polarity_fault"] == "detected",
            "failed simulation receipts",
        )
    total["value_checks"] = sum(r["value_checks"] for r in receipts.values())
    total["additions"] = len(slots)
    return dict(total)


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
