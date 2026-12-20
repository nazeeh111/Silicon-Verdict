"""Pair two detached fill choices on the identical placement and bare SPICE net.

All sign comparisons use rational values in units of 1e-24 F. A wire contributes
once per layout within a population. Populations overlap. Clock and calibration
wires are retained as distinct populations. This never predicts propagation time.
"""

import argparse
import csv
import io
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from itertools import product
from pathlib import Path

from manufacturing.panels import extract
from manufacturing.records import digest, formatted, require

from . import carry, check_carry, networks, rational

RESULT = Path(__file__).with_name("fill-comparison.json")
ORDER = ("carryjoint", "carryflipjoint", "carryjoint60", "carryflipjoint60")
SIGNS = ("lower", "equal", "higher")


def headers(a, b):
    """Check the experimental controls before reading any result-wire deltas."""
    require(
        (a["design"] in ORDER and b["design"] == "strict-" + a["design"])
        or (
            a["design"] in extract.TILE_MANUAL
            and b["design"] == "strict-" + a["design"].removeprefix("manual-")
        ),
        "mismatched placements",
    )
    for key in ("extractor", "method", "pdk", "script", "technology"):
        require(a[key] == b[key], "changed " + key)
    old, new = [doc["records"]["bare"] for doc in (a, b)]
    for key in (
        "gds",
        "text_sha256",
        "values_sha256",
        "spice_cap_sha256",
        "capacitors",
        "elements",
        "signs",
    ):
        require(old[key] == new[key], "different bare " + key)
    require(a["numeric"]["bare"] == b["numeric"]["bare"], "bare histogram")
    require(a["diagnostic_manifest"] != b["diagnostic_manifest"], "duplicate proposal")
    x, y = [doc["records"]["filler"] for doc in (a, b)]
    require(x["gds"] != y["gds"], "identical fills")
    totals = [
        [
            Decimal(doc["numeric"][name]["sum_fF"])
            for name in ("bare", "filler", "drawing")
        ]
        for doc in (a, b)
    ]
    require(all(v.is_finite() for row in totals for v in row), "nonfinite capacitance")
    # The intermediate Magic files can differ even when the exported circuit
    # and every printed capacitor agree. Report both identities explicitly.
    return {
        "bare_geometry": old["gds"],
        "bare_network": old["text_sha256"],
        "bare_capacitors": old["values_sha256"],
        "bare_intermediate_equal": old["extraction_sha256"] == new["extraction_sha256"],
        "bare_intermediate_cap_rows": [
            old["ext_counts"]["cap"],
            new["ext_counts"]["cap"],
        ],
        "bare_fF": str(totals[0][0]),
        "isolated_minus_bare_fF": [str(v - u) for u, v, _ in totals],
        "drawing_minus_bare_fF": [str(w - u) for u, _, w in totals],
        "strict_sign_forecast": totals[1][1] < totals[1][0] < totals[1][2],
        "different_fill_multisets": x["values_sha256"] != y["values_sha256"],
    }


def graph(a, b):
    """Compare both archived transistor matches and the complete path census."""
    for key in (
        "pnl",
        "mapping",
        "cells",
        "controls",
        "history",
        "transistors",
        "diodes",
        "membership",
    ):
        require(a[key] == b[key], "incompatible " + key)
    require(a["models"]["bare"] == b["models"]["bare"], "bare passive network changed")
    require(len(a["membership"]["paths"]) == 3264, "wrong path count")
    return {
        "powered_netlist": a["pnl"],
        "mapping": digest(formatted(a["mapping"])),
        "membership": digest(formatted(a["membership"])),
        "conductors": len(a["mapping"]),
    }


def rows(data, key):
    return list(csv.DictReader(io.StringIO(data[key + ".csv"].decode())))


def match(first, strict):
    """Enforce bijective terminal, path-group and bare-value identity."""
    values = {}
    members = {k: [] for k in check_carry.GROUPS}
    seen = set()
    for x, y, p, q in zip(
        rows(first, "exact"),
        rows(strict, "exact"),
        rows(first, "signals"),
        rows(strict, "signals"),
        strict=True,
    ):
        name = x["net"]
        require(
            name == y["net"] == p["signal"] == q["signal"] and name not in values,
            "different signal",
        )
        require(
            p["spice_node"] == q["spice_node"] and p["spice_node"] not in seen,
            "different terminal",
        )
        seen.add(p["spice_node"])
        require(Fraction(x["bare"]) == Fraction(y["bare"]), "different bare load")
        for k, n in members.items():
            require(x[k] == y[k] == p[k] == q[k] and x[k] in ("0", "1"), "group drift")
            if x[k] == "1":
                n.append(name)
        values[name] = (Fraction(x["difference"]), Fraction(y["difference"]))
    return {k: {n: values[n] for n in names} for k, names in members.items()}


def statistics(values):
    require(bool(values), "empty population")
    counts = Counter((rational.sign(a), rational.sign(b)) for a, b in values.values())
    change = Counter(rational.sign(b - a) for a, b in values.values())
    moves = {n: b - a for n, (a, b) in values.items()}
    largest = max(abs(v) for v in moves.values())
    return {
        "count": len(values),
        "first_by_strict": [[counts[a, b] for b in SIGNS] for a in SIGNS],
        "strict_minus_first": {s: change[s] for s in SIGNS},
        "opposite": counts["higher", "lower"] + counts["lower", "higher"],
        "ties_changed": sum(
            counts[x, y]
            for x, y in product(SIGNS, repeat=2)
            if (x == "equal") != (y == "equal")
        ),
        "largest_change": str(largest),
        "examples": {
            k: [str(x) for x in values[k]]
            for k in sorted(values)
            if largest and abs(moves[k]) == largest
        },
    }


def compare(mode, *, deep=False, fetch=False):
    pair = (mode, "strict-" + mode)
    h = headers(*(extract.verify(m) for m in pair))
    files = [check_carry.load(m, raw=deep, fetch=fetch) for m in pair]
    tables = [check_carry.verify(m, f) for m, f in zip(pair, files, strict=True)]
    for key in ("paths", "nodes", "fingers", "diodes", "nets", "overlap", "units"):
        require(tables[0][key] == tables[1][key], "different " + key)
    if deep:
        records = [networks.load(m, raw=True, fetch=fetch) for m in pair]
        stamp = graph(*records)
        require(stamp["conductors"] == tables[0]["nodes"], "transistor correspondence")
        require(
            all(
                rec["source"] == t["source"]
                and rec["models"]["bare"]["spice"] == h["bare_network"]
                for rec, t in zip(records, tables, strict=True)
            ),
            "wrong projected source",
        )
        print("Matched archived graph", mode, stamp)
    matched = match(*files)
    report = {k: statistics(v) for k, v in matched.items()}
    for k, summary in report.items():
        matrix = summary["first_by_strict"]
        for j, vals in enumerate((matrix, list(zip(*matrix, strict=True)))):
            original = tables[j]["populations"][k]
            require(
                sum(map(sum, vals)) == original["count"]
                and [sum(v) for v in vals]
                == [original["directions"].get(sign, 0) for sign in SIGNS],
                "inconsistent marginal counts",
            )
    return {
        "identity": h,
        "paths": tables[0]["paths"],
        "adverse_fanout": mode == "carryflipjoint",
        "populations": report,
    }, matched


def run(deep=False, fetch=False):
    results = {}
    all_wires = {k: {} for k in check_carry.GROUPS}
    for m in ORDER:
        results[m], groups = compare(m, deep=deep or fetch, fetch=fetch)
        for k, data in groups.items():
            all_wires[k].update({m + "/" + name: v for name, v in data.items()})
    return {
        "schema": "sv-comparison-fill-1",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "protocol": carry.STRICT_PLAN,
        "units": "1e-24 F",
        "sign_order": SIGNS,
        "layouts": results,
        "pooled_by_layout_wire": {k: statistics(v) for k, v in all_wires.items()},
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--networks",
        action="store_true",
        help="also compare the archived transistor correspondences",
    )
    p.add_argument(
        "--fetch",
        action="store_true",
        help="retrieve missing Git evidence and compare graphs",
    )
    p.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args()
    d = run(args.networks, args.fetch)
    if args.record:
        with RESULT.open("xb") as fp:
            fp.write(formatted(d))
    require(RESULT.read_bytes() == formatted(d), "comparison record changed")
    for name, item in d["pooled_by_layout_wire"].items():
        print(
            name,
            item["count"],
            "opposite",
            item["opposite"],
            "ties changed",
            item["ties_changed"],
            item["strict_minus_first"],
        )
