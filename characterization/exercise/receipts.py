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


def check_suite(data, common, rows):
    """Reconstruct the scope and upper witnesses. The independent netlist
    evaluator checks disjointness for the lower-bound sets on real gates."""
    keys = ("layout", "corner", "lane", "output_bit", "endpoint")
    eligible = [
        r
        for r in rows
        if int(r["limiting"])
        and r["single_witness"]
        and not common[r["layout"]]["faults"]
    ]
    require(
        data["hardware"] is False
        and data["authorization"] is False
        and data["domain"] == "digital_smoke_test_only"
        and data["paths_sha256"] == sha((HERE / "paths.csv").read_bytes()),
        "wrong diagnostic scope",
    )
    require(
        len(eligible) == 77
        and data["targets"] == [{k: r[k] for k in keys} for r in eligible],
        "wrong diagnostic targets",
    )
    indices = [i for i, r in enumerate(eligible) if not r["common_witness"]]
    require(
        len(indices) == 20 and indices == data["supplemental_indices"],
        "wrong supplement targets",
    )
    sources = {int(r["source_bit"]) for r in eligible}
    subsets = [s["changes"] for s in data["partitions"]]
    require(
        sources == {0, 1, 8, 9}
        and len(subsets) == len({tuple(s) for s in subsets}) == 15
        and all(s and s == sorted(set(s)) and set(s) <= sources for s in subsets)
        and data["represented_transitions"] == 15 * 65536,
        "invalid projection",
    )
    for mode in ("one_bit", "any_pair"):
        for name, size, scope in (
            ("diagnostic", 11, range(77)),
            ("supplement", 4, indices),
        ):
            check = data[name][mode]
            suite = check["hex"]
            require(
                len(suite) == len(set(suite)) == check["minimum"] == size,
                "wrong suite length",
            )
            pack = check["incompatible_indices"]
            require(
                len(set(pack)) == len(pack) == size and set(pack) <= set(scope),
                "invalid packing indices",
            )
            for i, where in zip(scope, check["coverage"], strict=True):
                require(
                    len(where) == 1
                    and type(where[0]) is int
                    and 0 <= where[0] < size
                    and suite[where[0]] == eligible[i]["single_witness"],
                    "wrong diagnostic witness",
                )
    return data["diagnostic"]["any_pair"]["minimum"]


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
    diagnostic = read("diagnostic.json")
    total["diagnostic_pairs"] = check_suite(diagnostic, common, rows)
    require(
        sha((HERE / "diagnostic.json").read_bytes())
        == "3989223a07343630c36b35139d09a1662b6cd78e390583c012d69dd7d5e62ff0",
        "changed diagnostic receipt",
    )
    receipts = read("gates.json")["results"]
    for g in chain(
        receipts.values(), extra["gates"].values(), diagnostic["gates"].values()
    ):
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
