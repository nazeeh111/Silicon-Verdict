"""Sensitivity analysis for hidden requests, using *archived E* timing scores only.

Do not transfer these periods to F silicon. The fixed target table is a known
finite population for testing an estimator before an integration exists.
"""

import argparse
import csv
from fractions import Fraction
from itertools import product

from manufacturing.records import digest, formatted, require

from ..bypass.design import write
from . import mapping, visibility
from .design import MODES, TABLE, TABLE_SHA, WIDTHS

TOTAL = 1 << 65


def audit(rows, values, width):
    """Weights count all triples. Failures can vary arbitrarily within a class."""
    total = observed = truth = kept = 0
    biggest = 0
    positive = negative = 0
    for pair, (mass, gap) in zip(rows, values, strict=True):
        count = mass >> len({bit for bit in pair if bit >= width})
        require(
            count << len({bit for bit in pair if bit >= width}) == mass and count > 0,
            "non-integral count",
        )
        total += mass
        observed += count
        truth += mass * gap
        kept += count * gap
        biggest = max(biggest, abs(gap))
        if gap > 0:
            positive += mass
        if gap < 0:
            negative += mass
    missing = total - observed
    require(observed > 0 and total <= TOTAL, "mass")
    # For an arbitrary unknown omitted-mean difference h, the observed
    # contribution is kept / total. Solve (kept + missing * h) == 0.
    return {
        "total": str(total),
        "visible": str(observed),
        "whole_mean_fs": str(Fraction(truth, total)),
        "visible_mean_fs": str(Fraction(kept, observed)),
        "omitted_mean_to_tie_fs": str(Fraction(-kept, missing)) if missing else None,
        "oracle_cap_fs": biggest,
        "cap_lower_fs": str(Fraction(kept - missing * biggest, total)),
        "cap_upper_fs": str(Fraction(kept + missing * biggest, total)),
        "fixed_choice_regret_fs": str(
            Fraction(abs(truth), total) if (truth > 0) != (kept > 0) else Fraction(0)
        ),
        "direct_faster": str(negative),
        "neural_faster": str(positive),
    }


def study():
    require(digest(TABLE.read_bytes()) == TABLE_SHA, "E source")
    data = {}
    with TABLE.open(newline="") as f:
        for row in csv.DictReader(f):
            if row["layout"].endswith("-matched"):
                key = (
                    row["layout"].split("-")[0],
                    row["corner"],
                    int(row["carry"]),
                    int(row["k"]),
                )
                require(key not in data, "duplicate")
                data[key] = row
    keys = list(product((0, 1), range(33)))
    require(len(data) == 396, "panel length")
    out = {}
    for corner, width in product(visibility.CORNERS, WIDTHS):
        combined = {}
        for c, k in keys:
            pair = [data[m, corner, c, k] for m in MODES]
            bits = tuple(int(row["bit" + str(i)]) for row in pair for i in (0, 1))
            require(pair[0]["total"] == pair[1]["total"], "inconsistent population")
            combined[c, k] = bits
        for mode in MODES:
            for group in ("all", "earlier_support", "recovered"):
                selected = [
                    (c, k)
                    for c, k in keys
                    if group == "all"
                    or bool(data[mode, corner, c, k]["old_gap_fs"])
                    == (group == "earlier_support")
                ]
                single = [visibility.targets()[mode, corner, c, k] for c, k in selected]
                paired = [combined[c, k] for c, k in selected]
                scores = [
                    (
                        int(data[mode, corner, c, k]["total"]),
                        int(data[mode, corner, c, k]["gap_fs"]),
                    )
                    for c, k in selected
                ]
                solo = audit(single, scores, width)
                common = audit(paired, scores, width)
                require(
                    int(common["visible"]) <= int(solo["visible"]), "paired selection"
                )
                if group == "all":
                    require(int(solo["total"]) == TOTAL, "coverage")
                out[f"{mode}/{corner}/{width}/{group}"] = {
                    "single": solo,
                    "both_orders": common,
                }
    return formatted(
        {
            "schema": "sv-retention-sensitivity-1",
            "evidence": "historical_E_static_timing",
            "physical": False,
            "approved": False,
            "decision": "HOLD",
            "targets": TABLE_SHA,
            "scope": "Retrospective mask selection on archived E targets. No F timing.",
            "panels": out,
        }
    )


if __name__ == "__main__":
    import json

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    data = study()
    if args.record:
        write(mapping.RECORDS, {"sensitivity.json": data})
    require(
        (mapping.RECORDS / "sensitivity.json").read_bytes() == data,
        "changed sensitivity",
    )
    for key, panel in json.loads(data)["panels"].items():
        if "/tt/" not in key or key.endswith("/recovered"):
            continue

        def display(row):
            return [
                round(100 * int(row["visible"]) / int(row["total"]), 5),
                *[
                    round(float(Fraction(row[k]) / 1000), 3)
                    if row[k] is not None
                    else None
                    for k in (
                        "whole_mean_fs",
                        "visible_mean_fs",
                        "omitted_mean_to_tie_fs",
                        "cap_lower_fs",
                        "cap_upper_fs",
                        "fixed_choice_regret_fs",
                    )
                ],
            ]

        print(key, display(panel["single"]), display(panel["both_orders"]))
