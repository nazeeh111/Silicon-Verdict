"""Do simulated single-bit probes recover joint changes of static order?

Both sets of estimates were already public. This is a descriptive analysis.
No output is a chip observation, ability to excite a path or power-up clearance.
"""

import argparse
import csv
import io
import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

from asic.fourway import queries, support
from benchmark.assignment import study as assignment

from ..fourway.catalog import LAYOUTS, NAMES, identity, read
from ..model import digest, require
from . import independent, ranks

HERE = Path(__file__).resolve().parent
EVIDENCE = "conditional_asic_simulation"
RADII = (0, 25000)
CORNERS = ("ff", "tt", "ss")


def profiles():
    """Rebuild the 8 costs for each case from the original per-lane requests."""
    book = support.read()
    static = assignment.inputs()
    frozen = read()["vectors"]
    data = {mode: queries.audit(mode, book)["answers"] for mode in LAYOUTS}
    require(len(book["rows"]) == 818, "all shared probes")
    for view in CORNERS:
        yield (
            "static",
            view,
            tuple(tuple(static[f"{m}/{view}"][n] for n in NAMES) for m in LAYOUTS),
        )
    for row in book["rows"]:
        key = identity(row["a"], row["states"][0], row["bit"])
        require(
            frozen[key]["group"] == "shared"
            and row["word"] == row["a"] + 256 * row["states"][0],
            "different word",
        )
        for view in CORNERS:
            scores = []
            for m in LAYOUTS:
                lanes = {}
                for token in row["links"][m]:
                    trace = book["paths"][m][token]
                    result = data[m][trace["scripts"][view]]
                    slot = trace["lane"]
                    require(
                        result["status"] == "exact"
                        and slot not in lanes
                        and type(result["period_fs"]) is int,
                        "incomplete or repeated lane",
                    )
                    lanes[slot] = result["period_fs"]
                require(set(lanes) == set(range(6, 14)), "missing assignments")
                order = assignment.ORDER[m]
                scores.append(
                    tuple(
                        max(
                            lanes[6 + i]
                            for i, method in enumerate(order)
                            if method == n
                        )
                        for n in NAMES
                    )
                )
            yield key, view, tuple(scores)


def winner(row):
    least = min(row)
    return "+".join(n for n, x in zip(NAMES, row, strict=True) if x == least)


def signature(values):
    return tuple(map(ranks.signs, values))


@lru_cache(maxsize=8192)
def bounds(values, radius):
    a, b = tuple(tuple((v - radius, v + radius) for v in row) for row in values)
    report = ranks.compare(a, b, certificates=False)
    independent.verify(a, b, report)
    return report


def tabulate(key, view, values, reference):
    names = tuple(map(winner, values))
    static = tuple(map(winner, reference))
    actual = signature(values)
    expected = signature(reference)
    reverse = independent.reversals(*values)
    baseline = independent.reversals(*reference)
    row = {
        "case": key,
        "corner": view,
        **{
            f"{mode}_{name}_fs": values[i][j]
            for i, mode in enumerate(LAYOUTS)
            for j, name in enumerate(NAMES)
        },
        "leader_four": names[0],
        "leader_exchange4": names[1],
        "same_winners_as_static": int(names == static),
        "same_changes_as_static": int(reverse == baseline),
        "same_orders_as_static": int(actual == expected),
        "ties": sum(z.count(0) for z in actual),
        "changes": len(reverse),
    }
    exact = bounds(values, 0)
    require(exact["strict_reversal_counts"] == [len(reverse)], "point inversion count")
    row["best_common_total_fs"] = exact["best_common_total_excess_fs"][0]
    report = bounds(values, RADII[-1])
    counts = report["strict_reversal_counts"]
    pair = report["pairwise_limits"]
    cost = report["best_common_total_excess_fs"]
    row.update(
        {
            "possible_winner_relation": "|".join(report["winner_change"]),
            "separate_min": pair[0],
            "separate_max": pair[1],
            "joint_counts": "|".join(map(str, counts)),
            "joint_min": counts[0],
            "joint_max": counts[-1],
            "best_common_total_min_fs": cost[0],
            "best_common_total_max_fs": cost[1],
        }
    )
    return row


def census(rows):
    unique = {tuple(row[f"{m}_{n}_fs"] for m in LAYOUTS for n in NAMES) for row in rows}

    def count(field):
        return dict(Counter(str(x[field]) for x in rows))

    return {
        "probes": len(rows),
        "distinct_cost_tables": len(unique),
        "tied_order_rows": sum(v["ties"] > 0 for v in rows),
        "leader_pairs": dict(
            Counter(v["leader_four"] + "/" + v["leader_exchange4"] for v in rows)
        ),
        "nominal_reversals": count("changes"),
        "nominal_matches": {
            k: sum(v[k] for v in rows)
            for k in (
                "same_orders_as_static",
                "same_winners_as_static",
                "same_changes_as_static",
            )
        },
        "nominal_max_total_excess_fs": max(v["best_common_total_fs"] for v in rows),
        "sensitivity": {
            "joint_counts": count("joint_counts"),
            "possible_winner_relation": count("possible_winner_relation"),
            "positive_shared_choice_cost_forced": sum(
                v["best_common_total_min_fs"] > 0 for v in rows
            ),
            "separate_lower_too_low": sum(
                v["separate_min"] < v["joint_min"] for v in rows
            ),
            "separate_upper_too_high": sum(
                v["separate_max"] > v["joint_max"] for v in rows
            ),
        },
    }


def compute():
    rows = []
    reference = {}
    for key, view, table in profiles():
        if key == "static":
            reference[view] = table
        rows.append(tabulate(key, view, table, reference[view]))
    require(
        len(rows) == len({(z["case"], z["corner"]) for z in rows}) == 819 * 3,
        "coverage",
    )
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    csv_body = buffer.getvalue().encode()
    summary = {
        "schema": "sv-paired-estimates-1",
        "physical": False,
        "approved": False,
        "evidence": EVIDENCE,
        "experimental_role": "retrospective",
        "query_pins": queries.PINS,
        "static_pins": assignment.PINS,
        "catalog": support.PIN,
        "radii_fs": list(RADII),
        "rows_sha256": digest(csv_body),
        "static": rows[:3],
        "shared": {
            view: census([z for z in rows[3:] if z["corner"] == view])
            for view in CORNERS
        },
    }
    return summary, csv_body


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--record", action="store_true", help="write into an absent result directory"
    )
    args = p.parse_args()
    summary, body = compute()
    folder = HERE / "estimates"
    files = {
        "summary.json": (json.dumps(summary, indent=2, sort_keys=True) + "\n").encode(),
        "probes.csv": body,
    }
    if args.record:
        folder.mkdir(exist_ok=False)
        for name, contents in files.items():
            with (folder / name).open("xb") as stream:
                stream.write(contents)
    require(
        all((folder / k).read_bytes() == v for k, v in files.items()),
        "different paired calculations",
    )
    for label, group in summary["shared"].items():
        print(
            label,
            group["probes"],
            group["distinct_cost_tables"],
            group["nominal_matches"],
            group["nominal_reversals"],
        )
    print("Verified 2,457 timing tables at two radii", summary["rows_sha256"])


if __name__ == "__main__":
    main()
