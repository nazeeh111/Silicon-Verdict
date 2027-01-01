"""Cross-check the single-file explorer against the routed geometry and proofs."""

import argparse
import csv
import json
import re
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path

from .. import routes
from ..audit import must
from . import cli
from .availability import ledger

HERE = Path(__file__).resolve().parent
PAGE = HERE.parents[4] / "docs" / "wires" / "index.html"
DATA = '<script type="application/json" id="records">'
UNIT = 10**12


def line_path(points):
    return "".join(
        f"M{x} {y}" + (f"H{u}" if y == v else f"V{v}") for _, x, y, u, v in points
    )


def source():
    """Make the browser data entirely from verified tables and DEF archives."""
    table = (HERE / "thresholds.csv").read_bytes()
    records = list(csv.DictReader(table.decode().splitlines()))
    layouts = {}
    cases = {}
    for case, code in cli.CASES.items():
        name = code.split("/")[0]
        if name not in layouts:
            nets, digest = routes.design(name)
            wire_rows = []
            for wire, net in sorted(nets.items()):
                must(
                    re.fullmatch(r"clk(?:net_[0-9_a-z]+)?", wire),
                    "unexpected wire label",
                )
                wire_rows.append(
                    [wire, net["sinks"], net["length_nm"], line_path(net["lines"])]
                )
            layouts[name] = {"def": digest, "nets": wire_rows}
        indexes = {v[0]: j for j, v in enumerate(layouts[name]["nets"])}
        groups = []
        for scope in ("all_working_minimum", "survived_bounds"):
            rows = [r for r in records if r["model"] == code and r["catalog"] == scope]
            values = []
            for row in rows:
                a, b = (F(row[k]) * UNIT for k in ("floor_ff", "ceiling_ff"))
                must(
                    a.denominator == b.denominator == 1 and a > 0 and 0 <= b - a <= 1,
                    "interval",
                )
                values.append(
                    [int(a), int(b), [indexes[x] for x in row["wire_names"].split(",")]]
                )
            groups.append(
                {
                    "k": int(rows[0]["wires"]),
                    "total": int(rows[0]["all_subsets"]),
                    "cut": int(F(rows[0]["cutoff_ff"] or "0") * UNIT),
                    "sets": values,
                }
            )
        cases[case] = {"code": code, "view": name, "budgets": groups}
    return {
        "schema": "sv-wire-screen-1",
        "decision": "HOLD",
        "physical": False,
        "measurements": 0,
        "model": "isolated_capacitor_model",
        "csv": sha256(table).hexdigest(),
        "size": list(routes.SIZE),
        "layouts": layouts,
        "cases": cases,
    }


def packed():
    data = json.dumps(source(), sort_keys=True, separators=(",", ":"))
    must("<" not in data and "&" not in data, "unsafe embedded characters")
    return data


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--data", action="store_true", help="print only the browser records"
    )
    ap.add_argument(
        "--ledger", action="store_true", help="print the analytic cross-check"
    )
    args = ap.parse_args()
    if args.data:
        print(packed())
        return
    if args.ledger:
        print(json.dumps(ledger(), sort_keys=True))
        return
    html = PAGE.read_text()
    must(
        html.count(DATA) == 1 and html.split(DATA)[1].split("</script>")[0] == packed(),
        "explorer data changed",
    )
    results = ledger()
    must(
        json.loads((HERE / "availability.json").read_bytes()) == results,
        "changed recovery record",
    )
    for case, row in results.items():
        print(
            case,
            "working single losses",
            row["survivors"],
            "standby wires",
            len(row["pool"]),
            "worst limit (fF, rounded down)",
            row["worst_ff"],
        )
    print("Verified six comparisons on four routed layouts. No measurements. HOLD.")


if __name__ == "__main__":
    main()
