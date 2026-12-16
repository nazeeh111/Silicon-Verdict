"""A descriptive analysis of the two completed one-tile implementations."""

import argparse
import hashlib
import json
from fractions import Fraction as Q
from pathlib import Path

from . import robust as r

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] / "asic/fourway/records"
PLAN = "5169a8be26380cd703ffc22e7d8d3c7e50be081c519dad46aa50fa2209716886"
OUTCOME = "ecba27246e96ea1f6d4554d6f8b8f7260710d81d07a31aa35df4bdae3d40303d"
PINS = {
    "four": "0be4b73ac464ed5e675a84e1e900bc3c968d2c114bb3b74d75b974aef567144c",
    "exchange4": "c33f431d4ce94ffdd69a2dfdec43da049897fc6bf180ad6d44f664af47473478",
}
ORDER = {
    "four": (
        "direct",
        "signed",
        "signed",
        "direct",
        "binary",
        "skew",
        "skew",
        "binary",
    ),
    "exchange4": (
        "signed",
        "direct",
        "direct",
        "signed",
        "skew",
        "binary",
        "binary",
        "skew",
    ),
}
VIEWS = ("ff", "tt", "ss")
PATH = HERE / "results.json"


def original(path, pin):
    body = path.read_bytes()
    r.require(
        hashlib.sha256(body).hexdigest() == pin, "different experiment " + path.name
    )
    d = json.loads(body)
    r.require(
        d["physical"] is d["approved"] is False and d["plan"] == PLAN, "wrong scope"
    )
    return d


def lanes(row, order):
    controls = row["controls_fs"]
    registers = row["registers"]["held_max"]
    r.require(
        row["coverage"]["held_max"] == len(registers) == 107
        and set(controls) == {"1", "2", "3", "4", "14", "15"}
        and max(controls.values()) == row["ceiling_fs"],
        "control or endpoint count",
    )
    costs = {}
    for n in range(6, 14):
        group = [registers.get(str(8 * n + j)) for j in range(8)]
        r.require(
            all(z and type(z["fs"]) is int and z["fs"] > 0 for z in group),
            "missing or invalid endpoint",
        )
        value = max(z["fs"] for z in group)
        r.require(value == row["bank_fs"][str(n)], "inconsistent bank")
        name = order[n - 6]
        costs[name] = max(value, costs.get(name, 0))
    return costs


def inputs():
    tables = {}
    original_results = original(ROOT / "outcome.json", OUTCOME)
    r.require(
        original_results["uncertainty_fs"] == 250000
        and set(original_results["layouts"]) == set(PINS),
        "different STA or assignment",
    )
    for assignment, pin in PINS.items():
        d = original(ROOT / assignment / (assignment + ".json"), pin)
        static = d["answers"]["static"]
        r.require(
            d["mode"] == assignment and set(static) == set(VIEWS), "wrong conditions"
        )
        for view in VIEWS:
            scores = lanes(static[view], ORDER[assignment])
            check = original_results["layouts"][assignment]["static"][view]
            r.require(
                scores == check["worst_fs"]
                and min(scores.values()) - static[view]["ceiling_fs"]
                == check["control_fs"]
                > 0,
                "different copy or clock",
            )
            tables[assignment + "/" + view] = scores
    return tables


def scaled(value):
    q = Q(value) * 4
    r.require(q.denominator == 1, "inexact quarter-femtosecond")
    return q.numerator


def menus(tables):
    results = []
    for n in range(1, 5):
        terms = r.shortlists(tables, n)
        stressed = r.shortlists(tables, n, 25000)
        for subset, value in terms.items():
            other = [m for m in r.names(tables) if m not in subset]
            headroom = None
            if other and value == 0:
                headroom = min(
                    min(row[k] for k in other) - min(row[k] for k in subset)
                    for row in tables.values()
                )
            results.append(
                {
                    "subset": list(subset),
                    "worst_fs": value,
                    "worst_at_25ps_fs": stressed[subset],
                    "twice_zero_loss_radius_fs": headroom,
                }
            )
    return results


def report(tables):
    leader, critical, trials = r.stability(tables)
    attacks = {}
    for rival, (a, s, bounds, w) in trials.items():
        common, comparator, bias, scores = r.shared(tables, leader, rival)
        r.require(common >= a, "subset has a smaller radius")
        attacks[rival] = {
            "shared": {
                "radius_quarter_fs": scaled(common),
                "comparator": comparator,
                "bias_quarter_fs": {k: scaled(v) for k, v in bias.items()},
                "loss_quarter_fs": {k: scaled(v) for k, v in scores.items()},
            },
            "radius_quarter_fs": scaled(a),
            "active": s,
            "all_bounds_quarter_fs": {key: scaled(v) for key, v in bounds.items()},
            "table_quarter_fs": {
                key: {k: scaled(q) for k, q in row.items()} for key, row in w.items()
            },
            "loss_quarter_fs": {key: scaled(v) for key, v in r.worst(w).items()},
        }
    return {
        "costs_fs": tables,
        "worst_fs": r.worst(tables),
        "leader": leader,
        "first_tie_quarter_fs": scaled(critical),
        "closest": [k for k, (a, *_) in trials.items() if a == critical],
        "challenges": attacks,
        "menus": menus(tables),
        "relative_pct": {
            k: str(
                100 * max(Q(row[k], min(row.values())) - 1 for row in tables.values())
            )
            for k in r.names(tables)
        },
    }


def calculate():
    d = inputs()
    return {
        "stage": "routed_held_command_static_timing",
        "approved": False,
        "physical": False,
        "outcome": "HOLD",
        "scope": "retrospective",
        "original": OUTCOME,
        "inputs": PINS,
        "full": report(d),
        "per_corner": {
            c: report({k: v for k, v in d.items() if k.endswith("/" + c)})
            for c in VIEWS
        },
    }


def encoded(doc):
    return (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    results = calculate()
    data = encoded(results)
    if args.write:
        with PATH.open("xb") as out:
            out.write(data)
    r.require(PATH.read_bytes() == data, "stale sensitivity result")
    print(hashlib.sha256(data).hexdigest(), "HOLD")
    for key, obj in [("full", results["full"]), *results["per_corner"].items()]:
        print(
            key,
            obj["worst_fs"],
            obj["leader"],
            obj["closest"],
            obj["first_tie_quarter_fs"] / 4000,
        )
    print(
        [
            (k, w["active"], w["radius_quarter_fs"] / 4000)
            for k, w in results["full"]["challenges"].items()
        ]
    )
    print([v for v in results["full"]["menus"] if len(v["subset"]) == 2])
