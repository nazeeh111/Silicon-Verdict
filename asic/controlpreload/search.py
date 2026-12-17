"""Recover static leaders and orders under probe-dependent monitor activity."""

import argparse
import csv
import io
import json
from itertools import combinations
from pathlib import Path

from bench.fourpair import raw, suites
from bench.model import digest, require, sha
from firmware.fourway import POSITIONS

from . import graph

HERE = Path(__file__).resolve().parent
OUT = HERE / "records"
PLAN = "26afb88fe4b802c96dba8404a82aafc239cdc1a64ff9480fa845fcb4d7ecb12a"
COMMIT = "ad92b19f59fd8a034d5d30a5f4f08abb6cb479fb"
GUARD = 50001


def problem(target, grid, limits):
    # Six contexts, each with four method maxima, eight individual costs
    # and the bound for the switching control endpoints on that probe.
    names = sorted(grid)
    require(set(names) == set(limits), "incomplete monitor menu")
    columns = []
    leaders = []
    order = []
    controls = []
    for m in graph.MODES:
        for v in graph.CORNERS:
            start = len(columns)
            prefix = m + "/" + v + "/"
            measure = target[m]["static"][v]
            mapped = measure["worst_fs"]
            ids = sorted(range(4), key=lambda i: mapped[raw.NAMES[i]])
            require(len(set(mapped.values())) == 4, "strict ranking required")
            for i in range(4):
                slot = [j for j, k in enumerate(POSITIONS[m]) if k == i]
                columns.append([max(grid[t][m, v][j] for j in slot) for t in names])
            for i, j in combinations(ids, 2):
                check = (
                    start + i,
                    start + j,
                    prefix + raw.NAMES[i] + "<" + raw.NAMES[j],
                )
                order.append(check)
                if i == ids[0]:
                    leaders.append(check)
            bound = len(columns)
            columns.append([limits[tag][m, v] for tag in names])
            for j in range(8):
                controls.append((bound, len(columns), prefix + f"control<{j + 6}"))
                columns.append([grid[t][m, v][j] for t in names])
    profiles = {}
    for tag, data in zip(names, zip(*columns, strict=True), strict=True):
        profiles.setdefault(data, []).append(tag)
    require(
        len(leaders) == 18 and len(order) == 36 and len(controls) == 48,
        "comparison coverage",
    )
    return (
        tuple(profiles),
        tuple(profiles.values()),
        {"leaders": leaders, "order": order},
        controls,
    )


def optimum(rows, criteria, control):
    # A probe can itself raise the reference maximum. First find the
    # greatest control-feasible subset, even when the whole menu fails.
    greatest, _ = suites.peel(rows, suites.constraints([], control, 0))
    if not greatest:
        return None
    low = suites.slack(rows, greatest, criteria)
    high = 1 + min(
        max(r[b] for r in rows) - min(r[a] for r in rows) for a, b, _ in criteria
    )
    while low + 1 < high:
        pivot = (low + high) // 2
        feasible, _ = suites.peel(rows, suites.constraints(criteria, control, pivot))
        if feasible:
            low = pivot
        else:
            high = pivot
    return low


def decision(rows, groups, criteria, control):
    peak = optimum(rows, criteria, control)
    levels = {"nominal": 1, "robust": GUARD}
    if peak is not None:
        levels.update(optimal=peak, tighter=peak + 1)
    scores = {}
    for name, minimum in levels.items():
        rules = suites.constraints(criteria, control, minimum)
        active, steps = suites.peel(rows, rules)
        require(
            (peak is not None and peak >= minimum) == bool(active),
            "gap and feasibility disagree",
        )
        size = sum(len(groups[i]) for i in active)
        lost = [sorted(tag for i in group for tag in groups[i]) for group in steps]
        require(size + sum(map(len, lost)) == sum(map(len, groups)), "probe loss")
        entry = {
            "minimum_fs": minimum,
            "greatest_size": size,
            "removed_by_round": lost,
            "surviving_keys_sha256": digest(
                (
                    "\n".join(sorted(tag for i in active for tag in groups[i])) + "\n"
                ).encode()
            ),
        }
        if active:
            select = suites.compact(rows, active, rules)
            entry.update(
                example=[groups[i][0] for i in select],
                example_lead_fs=suites.slack(rows, select, criteria),
                example_guard_fs=suites.slack(rows, select, control),
            )
        scores[name] = entry
    return {"maximum_lead_fs": peak, "levels": scores}


def payload():
    require(sha(HERE / "plan.md") == PLAN, "preload plan drift")
    target, grid = raw.grid()
    designs, limits, census, details = graph.table()
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        [
            "case",
            "policy",
            "layout",
            "retained_state_bit_mask",
            "ff_fs",
            "tt_fs",
            "ss_fs",
        ]
    )
    writer.writerows(details)
    table = stream.getvalue().encode()
    cases = {}
    for policy in graph.POLICIES:
        rows, groups, questions, guard = problem(target, grid, limits[policy])
        profiles = {}
        for m in graph.MODES:
            for v in graph.CORNERS:
                raw_values = [z[m, v] for z in limits[policy].values()]
                ceiling = target[m]["static"][v]["ceiling_fs"]
                require(max(raw_values) <= ceiling, "inconsistent endpoint maximum")
                profiles[f"{m}/{v}"] = {
                    "static_fs": ceiling,
                    "minimum_fs": min(raw_values),
                    "maximum_fs": max(raw_values),
                    "distinct": len(set(raw_values)),
                }
        cases[policy] = {
            "distinct_profiles": len(groups),
            "control_bounds": profiles,
            "targets": {
                k: decision(rows, groups, goal, guard) for k, goal in questions.items()
            },
        }
    summary = {
        "schema": "sv-control-preload-1",
        "commitment": COMMIT,
        "plan_sha256": PLAN,
        "evidence": "conditional_asic_simulation",
        "physical": False,
        "approved": False,
        "condition": "ideal_two_edge_state",
        "cases": len(grid),
        "control_guard_fs": GUARD,
        "control_sha256": digest(table),
        "designs": designs,
        "maximizing_endpoints": census,
        "policies": cases,
    }
    return summary, table


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    doc, data = payload()
    deliver = {
        "active.csv": data,
        "summary.json": (json.dumps(doc, sort_keys=True, indent=2) + "\n").encode(),
    }
    if args.record:
        OUT.mkdir(exist_ok=False)
        for k, b in deliver.items():
            with (OUT / k).open("xb") as f:
                f.write(b)
    require(
        all((OUT / k).read_bytes() == b for k, b in deliver.items()),
        "changed experiment",
    )
    for k, v in doc["policies"].items():
        for goal, row in v["targets"].items():
            print(
                k, v["distinct_profiles"], goal, row["maximum_lead_fs"], "fs max lead"
            )
            for name, result in row["levels"].items():
                print(
                    name,
                    result["greatest_size"],
                    result.get("example"),
                    result.get("example_guard_fs"),
                )
    print(
        "Verified 818 shared probes for two policies, assignments and all corners",
        sha(OUT / "summary.json"),
    )


if __name__ == "__main__":
    main()
