"""Standalone scoring and uncertainty audit of the 1,152 paired rows.

No lab results or design software required. This reader intentionally does
not import the model, synthesis, timing analysis or first scoring program.
"""

import csv
import io
import json
from fractions import Fraction
from hashlib import sha256
from itertools import combinations, product
from pathlib import Path

BASE = Path(__file__).resolve().parent / "records"
EXPECTED = "fe55c8c2a7d541c57629c46779dea871e009f8c8e1c342d86f35801538dddcb1"
NAMES = ("offset", "offsetwide", "offsetswapwide")
METHODS = ("direct", "signed", "binary", "skew")
PVT = ("ff", "tt", "ss")
EDGES = ("rise", "fall")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def decode(content):
    data = list(csv.DictReader(io.StringIO(content.decode())))
    keys = {}
    for r in data:
        mode = r["layout"]
        lane = int(r["lane"])
        bit = int(r["bit"])
        key = (mode, r["corner"], r["source_edge"], lane, bit)
        method = (lane // 4) * 2 + (((lane >> 1) ^ lane ^ int(mode == NAMES[-1])) & 1)
        check(
            key not in keys and r["method"] == METHODS[method],
            "duplicate or relabelled path",
        )
        values = list(map(int, (r["functional_fs"], r["copy_fs"])))
        check(
            min(values) > 0 and values[0] - values[1] == int(r["difference_fs"]),
            "difference",
        )
        check(int(r["functional_fork_fs"]) == int(r["copy_fork_fs"]), "fork moved")
        keys[key] = (r["method"], values[0], values[1], int(r["functional_fork_fs"]))
    check(set(keys) == set(product(NAMES, PVT, EDGES, range(8), range(8))), "frame")
    return keys


def assess(keys, records):
    summaries = {}
    for mode in NAMES:
        group = records["outcomes"][mode]
        winners = []
        margin = {(a, b): [] for a, b in combinations(METHODS, 2)}
        reversals = []
        controller = []
        ordering = {}
        naive_changes = 0
        changed_values = 0
        for corner in PVT:
            published = group["corners"][corner]
            raw = json.loads((BASE / "timing" / f"{mode}-{corner}.rpt").read_bytes())
            costs = {}
            primary = {}
            corrected = {}
            wrong = {}
            for method in METHODS:
                block = [
                    (edge, j, a, b)
                    for (layout, c, edge, _, j), (m, a, b, _) in keys.items()
                    if layout == mode and c == corner and m == method
                ]
                check(len(block) == 32, "copy counts")
                costs[method] = max(x[2] for x in block)
                pairs = [(a, b) for d, j, a, b in block if d == "rise" and j == 7]
                primary[method] = max(a for a, b in pairs)
                corrected[method] = max(a - b for a, b in pairs)
                wrong[method] = primary[method] - max(b for a, b in pairs)
                changed_values += int(wrong[method] != corrected[method])
            check(
                costs == published["period_fs"]
                and corrected == published["corrected_bit7_rise_fs"]
                and primary == published["bit7_rise_fs"],
                "wrong method costs",
            )
            check(
                sorted(m for m in costs if costs[m] == min(costs.values()))
                == published["winners"],
                "minimum",
            )
            ordering[corner] = costs
            winners.append("skew" in published["winners"] if corner == "tt" else None)
            controller.append(
                20_000_000 <= max(costs.values()) <= 100_000_000
                and 0 < raw["unrestricted"]["control_fs"] < max(costs.values())
            )
            for (a, b), bucket in margin.items():
                base = primary[b] - primary[a]
                delta = corrected[b] - corrected[a]
                naive_changes += int((wrong[b] - wrong[a]) * delta < 0)
                bucket.append((base, delta))
            for sign in EDGES:
                left, right = (raw[k][sign] for k in ("filter", "bypass"))
                check(len(left) == len(right) == 80 and left[64:] == right[64:], "taps")
                check(
                    len({v["last_stage_fs"] for row in (left, right) for v in row[:64]})
                    == 1,
                    "multiple forks",
                )
                for k in range(64):
                    _, full, copy, fork = keys[mode, corner, sign, k // 8, k % 8]
                    check(
                        full == left[k]["period_fs"]
                        and copy == right[k]["period_fs"]
                        and fork == left[k]["last_stage_fs"]
                        and left[k]["end"] == right[k]["end"] == k,
                        "check routed pair",
                    )
                thresholds = [v["period_fs"] for v in left[64:]]
                check(
                    thresholds == published["tap_model"][sign]["taps_fs"], "tap table"
                )
                for j in range(15):
                    gap = thresholds[j + 1] - thresholds[j]
                    if gap <= 0:
                        reversals.append([corner, sign, 110 + j, gap])
        check(group["H1"] == all(controller) and group["H2"] == winners[1], "H1 or H2")
        robust = {}
        for (a, b), rows in margin.items():
            name = a + "/" + b
            direction = (
                1
                if all(min(pair) > 0 for pair in rows)
                else -1
                if all(max(pair) < 0 for pair in rows)
                else 0
            )
            # A raw difference has two uncertain operands. A difference
            # between two paired differences can have four. The maximum
            # of two within-lane numbers is 1-Lipschitz in the sup norm.
            radius = min(
                min(Fraction(direction * x, 2), Fraction(direction * y, 4))
                for x, y in rows
            )
            primary_rule = all(
                min(x * direction, y * direction) > 50_000 for x, y in rows
            )
            strict = radius > 25_000
            check(group["paired_bit7"][name]["passes"] == primary_rule, "H3 pair")
            robust[name] = {
                "winner": a if direction == 1 else b if direction == -1 else None,
                "primary_pass": primary_rule,
                "four_threshold_pass": strict,
                "radius_limit_fs": str(radius),
            }
        check(group["H3"] == any(v["primary_pass"] for v in robust.values()), "H3")
        summaries[mode] = {
            "tap_order_failures": reversals,
            "pairing_order_changed_values": changed_values,
            "pairing_order_reversals": naive_changes,
            "gaps": robust,
            "order": ordering,
        }
    return summaries


def result():
    blob = (BASE / "endpoint_pairs.csv").read_bytes()
    check(sha256(blob).hexdigest() == EXPECTED, "unexpected registered observations")
    records = json.loads((BASE / "assessment.json").read_bytes())
    check(
        records["physical"] is records["approved"] is False
        and records["missing"] == ["offsetswap"]
        and records["paired"] == list(NAMES[1:]),
        "frame identity",
    )
    out = assess(decode(blob), records)
    for corner in PVT:
        signs = {}
        p, q = [out[layout]["order"][corner] for layout in NAMES[1:]]
        for a, b in combinations(METHODS, 2):
            if (p[a] - p[b]) * (q[a] - q[b]) < 0:
                signs[a + "/" + b] = True
        check(set(signs) == set(records["layout_reversals"][corner]), "placement sign")
    return {
        "source": EXPECTED,
        "physical": False,
        "analysis": "posthoc_uncertainty",
        "cases": out,
    }


if __name__ == "__main__":
    obj = result()
    check(
        json.loads((BASE / "uncertainty.json").read_bytes()) == obj, "stale sensitivity"
    )
    for k, summary in obj["cases"].items():
        print(
            k,
            len(summary["tap_order_failures"]),
            "nonascending taps,",
            sum(r["four_threshold_pass"] for r in summary["gaps"].values()),
            "pairs pass the four-threshold test,",
            summary["pairing_order_changed_values"],
            "unpaired scores differ,",
            summary["pairing_order_reversals"],
            "unpaired signs reverse",
        )
    print("Verified all 1,152 pairs and 18 reference orders from the archived tables.")
