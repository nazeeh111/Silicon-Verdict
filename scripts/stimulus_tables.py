"""Compact projections of registered clock comparisons and exact multiplier diagnostics."""

import functools
import operator
from collections import Counter

from bench.panels import compressed
from manufacturing.records import require

DSP = "asic/deployment/records/"
PRODUCT = "asic/product/records/mask/"
CORNERS = ("ff", "tt", "ss")
SIDES = ("base", "exchange")


def timing(read):
    outcome = read(PRODUCT + "evaluation.json")
    chosen = read(PRODUCT + "selected.json")
    global_product = read(PRODUCT + "study.json")
    dsp = read(DSP + "conditional/summary.json")
    prior = read(DSP + "shared.json")
    grid = read(DSP + "changes.csv")
    require(
        outcome["tally"] == {"exact": 324} and dsp["counts"] == {"exact": 648},
        "directed population",
    )
    pairs = {}
    for i, (key, first, second, title) in enumerate(
        [
            (
                "u_CSAwallace_cla8/prefix",
                "Wallace",
                "Prefix",
                "Product · Wallace and Prefix",
            ),
            (
                "direct/u_CSAwallace_cla8",
                "Direct",
                "Wallace",
                "Product · Direct and Wallace",
            ),
            ("direct/prefix", "Direct", "Prefix", "Product · Direct and Prefix"),
        ]
    ):
        g = global_product["comparisons"][key]
        arm = chosen["comparisons"][key]
        tests = []
        for n, p in enumerate([arm["target"], *arm["references"]]):
            name = key + ("/target" if n == 0 else "/reference" + str(n - 1))
            rec = outcome["rows"][name]["decision"]
            views = {}
            for c in CORNERS:
                v = [pair[0] for pair in rec["values_fs"][c]]
                require(
                    v == [pair[1] for pair in rec["values_fs"][c]],
                    "expected exact points",
                )
                views[c] = [v, chosen["controls_fs"][c]]
            tests.append(
                {
                    "name": name,
                    "words": [p["u"], p["v"], p["q2"]],
                    "input": p["mask"],
                    "path": [p["launch"], p["bit"]],
                    "winner": p["score"]["winner"],
                    "predicted": p["score"]["score_fs"],
                    "lead": rec["signed_gap_fs"],
                    "room": rec["minimum_clearance_fs"],
                    "clear": rec["strict_25ps"],
                    "views": {"product": views},
                }
            )
        panels = {
            c: functools.reduce(operator.iadd, g["views"][c]["copies_fs"], [])
            for c in CORNERS
        }
        pairs["product" + str(i)] = {
            "title": title,
            "methods": [first, second],
            "type": "product",
            "tests": tests,
            "worst": {"product": panels},
        }
    for k in ("compiler", "ordinary", "digits"):
        arm = prior["arms"][k]
        a, b = arm["coefficients"]
        pairs[k] = {
            "title": f"Filter · {a}A + {b}Q",
            "methods": [s.capitalize() for s in arm["methods"]],
            "type": "dsp",
        }
        base = {}
        for side in SIDES:
            base[side] = {}
            for c in CORNERS:
                chosen_rows = [
                    r
                    for r in grid
                    if (r["arm"], r["assignment"], r["corner"]) == (k, side, c)
                    and r["copy"] in ("1", "2")
                ]
                require(len(chosen_rows) == 2, "replica coverage")
                base[side][c] = [
                    int(r[column])
                    for column in ("first_fs", "second_fs")
                    for r in sorted(chosen_rows, key=lambda v: v["copy"])
                ]
        tests = []
        for n, p in enumerate([arm["target"], *arm["draw"]]):
            name = k + ("-target" if n == 0 else "-draw" + str(n - 1))
            record = dsp["cases"][name]
            vv = {}
            for i, side in enumerate(SIDES):
                vv[side] = {}
                for j, c in enumerate(CORNERS):
                    pos = 3 * i + j
                    vv[side][c] = [record["values_fs"][pos], record["limits_fs"][pos]]
            tests.append(
                {
                    "name": name,
                    "words": p["states"],
                    "input": p["ab"][0],
                    "path": [p["launch"], p["bit"]],
                    "winner": p["winner"],
                    "predicted": record["sdf_fs"],
                    "lead": record["predicted_gap_fs"],
                    "room": record["overhead_fs"],
                    "clear": record["clear"],
                    "views": vv,
                }
            )
        pairs[k].update(worst=base, tests=tests)
    for item in pairs.values():
        for item_row in item["tests"]:
            worst_gap = []
            clearance = []
            for views in item_row["views"].values():
                for values, control in views.values():
                    first, second = values[:2], values[2:]
                    good, slow = (
                        (second, first) if item_row["winner"] else (first, second)
                    )
                    worst_gap.append(
                        min(slow) - max(good)
                        if item["type"] == "product"
                        else min(x - y for x, y in zip(slow, good, strict=True))
                    )
                    clearance.append(min(values) - control)
            require(
                min(worst_gap) == item_row["lead"]
                and min(clearance) == item_row["room"]
                and (min(*worst_gap, *clearance) > 50000) == item_row["clear"],
                "timing screen changed",
            )
    return pairs


def plans(read):
    proof = read("asic/compaction/verified.json")
    receipts = read("asic/compaction/reachability.json")
    catalogue = read("bench/panels/suites.json")
    command = read("bench/panels/shared.json")
    require(
        0 < len(proof["summary"]) == 2
        and proof["certificate"] == receipts["certificate"] == catalogue["certificate"],
        "scope",
    )
    output = {}
    for mode in compressed.MODES:
        entries = compressed.read(mode)["vectors"]
        grouped = compressed.groups(entries)
        rows = []
        for k, tags in grouped.items():
            test = entries[k]
            u, v = test["operands"]
            launch = test["launch"]
            require(
                u ^ v == 1 << launch
                and all(entries[t]["operands"] == [u, v] for t in tags),
                "shared words",
            )
            targets = []
            for tag in tags:
                t = entries[tag]
                targets.append([t["lanes"][0], t["lanes"][2], t["bit"], tag])
            rows.append([launch, u, v, targets])
        rows.sort(key=lambda x: (x[0], x[1]))
        checks = read("bench/panels/readback/mask-" + mode + "/result.json")
        require(
            len(rows) == checks["tests"] == command[mode]["acquisitions"]
            and checks["reads"] == 256 * len(rows)
            and len(entries) == command[mode]["registrations"] == checks["targets"],
            "readback trials",
        )
        output[mode] = {
            "rows": rows,
            "events": command[mode]["events"],
            "reads": checks["reads"],
            "positions": len(entries),
            "counts": dict(Counter(r[0] for r in rows)),
        }
    return {
        "sets": output,
        "minima": proof["summary"],
        "unchanged": receipts["unchanged_assigned_position"],
    }
