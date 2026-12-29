"""Sharp descriptive limits when multiple routed layouts share one forecast.

Each minimization has its own optimum. Outcomes enter the calculation, so none
of the minima are prospective scores. The denominator is the fixed panel.
"""

import argparse
import csv
import io
import json
from fractions import Fraction as Q
from itertools import product
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ...bypass.design import write
from . import forecast as f
from . import stage

HERE = stage.HERE / "analysis"
LABELS = tuple(product(f.ORDERS, f.WIDTHS))
BAND_FS = 50_000
GROUPS = {
    "all_together": lambda order, width: 0,
    "order_known": lambda order, width: order,
    "width_known": lambda order, width: width,
    "both_known": lambda order, width: (order, width),
}


def mean(values):
    seq = tuple(values)
    require(len(seq) > 0, "empty group")
    return Q(sum(seq), len(seq))


def optimum(gaps):
    """Mean absolute error in fs, excess period in fs and wrong mass."""
    ordered = sorted(gaps)
    require(bool(ordered), "no gaps")
    median = ordered[(len(ordered) - 1) // 2]
    # Loss for Direct is the positive part of the signed gap. Neural incurs
    # its negative part. A tie has no cost for either choice.
    direct = mean(max(g, 0) for g in ordered)
    neural = mean(max(-g, 0) for g in ordered)
    regret = min(direct, neural)
    require(2 * regret == direct + neural - abs(mean(ordered)), "loss identity")
    return {
        "mae_fs": mean(abs(g - median) for g in ordered),
        "selectable_excess_fs": regret,
        "wrong_mass": Q(
            min(sum(g > 0 for g in ordered), sum(g < 0 for g in ordered)),
            len(ordered),
        ),
    }


def weights(equal):
    return {
        x: Q(1, 66) if equal else Q(1, 1 << (1 + min(32, x[1] + 1))) for x in f.CLASSES
    }


def read(raw):
    records = {}
    fixed = {}
    for row in csv.DictReader(io.StringIO(raw.decode("ascii"))):
        t = row["corner"]
        c, k = int(row["carry"]), int(row["k"])
        order, width = stage.split(row["layout"])
        key = t, order, width, c, k
        g = int(row["gap_fs"])
        require(
            key not in records
            and g == int(row["direct_fs"]) - int(row["neural_fs"])
            and 0 <= k <= 32
            and int(row["cases"]) == (1 << (64 - min(32, k + 1))),
            "duplicate row, wrong gap or wrong population",
        )
        pred = tuple(Q(row[name + "_forecast_fs"]) for name in f.METHODS)
        require(
            fixed.setdefault((t, order, c, k), pred) == pred,
            "forecast depends on width",
        )
        records[key] = g
    expected = set(product(f.CORNERS, f.ORDERS, f.WIDTHS, (0, 1), range(33)))
    require(set(records) == expected, "incomplete decision panel")
    return records


def group_floor(rows, mass, group):
    """Choose once per group, separately for each class or for its mean."""
    require(
        set(rows) == set(LABELS)
        and all(set(r) == set(mass) for r in rows.values())
        and min(mass.values()) > 0
        and sum(mass.values()) == 1,
        "incomplete design or weight table",
    )
    groups = {}
    for design, data in rows.items():
        groups.setdefault(group(*design), []).append(data)
    costs = {}
    for layouts in groups.values():
        share = Q(len(layouts), len(rows))
        means = [sum(mass[x] * layout[x] for x in mass) for layout in layouts]
        whole = optimum(means)["selectable_excess_fs"]
        costs["whole_excess_fs"] = costs.get("whole_excess_fs", 0) + share * whole
        for x, prob in mass.items():
            for metric, loss in optimum([r[x] for r in layouts]).items():
                costs[metric] = costs.get(metric, 0) + share * prob * loss
    return costs


def paired(left, right, mass):
    """Contrasts for two layouts sharing the same nominal protection width."""
    require(set(left) == set(right) == set(mass), "unequal class sets")
    a, b = (sum(mass[x] * gaps[x] for x in mass) for gaps in (left, right))
    switched = sum(mass[x] for x in mass if left[x] * right[x] < 0)
    strict = sum(
        mass[x]
        for x in mass
        if left[x] * right[x] < 0 and min(abs(left[x]), abs(right[x])) > BAND_FS
    )
    centre, half = (a + b) / 2, (a - b) / 2
    require(
        0 <= strict <= switched <= 1
        and (abs(centre) < abs(half)) == (a * b < 0)
        and (centre + half, centre - half) == (a, b),
        "order contrast",
    )
    return {
        "paired_gap_fs": str(centre),
        "half_difference_fs": str(half),
        "opposite_means": a * b < 0,
        "strict_opposite_means": a * b < 0 and min(abs(a), abs(b)) > BAND_FS,
        "class_switch_mass": str(switched),
        "strict_switch_mass": str(strict),
    }


def report(folder=HERE):
    csv_data = (folder / "classes.csv").read_bytes()
    score = (folder / "results.json").read_bytes()
    doc = json.loads(score)
    require(
        doc["classes"] == digest(csv_data)
        and doc["forecast"] == digest(f.OUT.read_bytes())
        and doc["physical"] is doc["approved"] is False
        and doc["measurements"] == 0
        and doc["decision"] == "HOLD"
        and doc["evidence"] == "extracted_static_timing",
        "wrong source for decision bounds",
    )
    data = read(csv_data)
    summaries = {}
    for t, population in product(f.CORNERS, ("uniform", "equal")):
        key = t + "/" + population
        mass = weights(population == "equal")
        table = {(o, w): {x: data[t, o, w, *x] for x in mass} for o, w in LABELS}
        for (o, w), row in table.items():
            observed = doc["layouts"][f"{o}-f{w}/{t}"][population]
            require(
                sum(mass[x] * g for x, g in row.items())
                == Q(observed["actual_gap_fs"]),
                "mean period gap",
            )
        floors = {k: group_floor(table, mass, g) for k, g in GROUPS.items()}
        for name in f.METHODS:
            actual = doc["totals"][key]["rules"][name]
            for metric, lower in floors["order_known"].items():
                require(
                    0
                    == floors["both_known"][metric]
                    <= lower
                    <= floors["all_together"][metric]
                    and 0
                    <= floors["width_known"][metric]
                    <= floors["all_together"][metric]
                    and lower <= Q(actual[metric]),
                    "forecast lower bound",
                )
        summaries[key] = {
            "minima": {k: {m: str(x) for m, x in y.items()} for k, y in floors.items()},
            "pairs": {
                str(w): paired(table[f.ORDERS[0], w], table[f.ORDERS[1], w], mass)
                for w in f.WIDTHS
            },
        }
    return {
        "schema": "sv-f-decision-limits-1",
        "evidence": "extracted_static_timing",
        "prospective": False,
        "measurements": 0,
        "decision": "HOLD",
        "approved": False,
        "physical": False,
        "results_sha256": digest(score),
        "classes_sha256": digest(csv_data),
        "threshold_fs": BAND_FS,
        "outcomes": summaries,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--folder", type=Path, default=HERE)
    cli.add_argument(
        "--out", type=Path, help="write to a new directory or match existing bytes"
    )
    args = cli.parse_args()
    result = report(args.folder)
    raw = formatted(result)
    if args.out:
        write(args.out, {"limits.json": raw})
    require(
        (args.out or HERE).joinpath("limits.json").read_bytes() == raw,
        "different limits",
    )
    for key, row in result["outcomes"].items():
        print(
            key, "order known, minima in fs or fractions", row["minima"]["order_known"]
        )
