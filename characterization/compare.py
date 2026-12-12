"""Audit the complete finite frame without EDA executables or a PDK."""

import csv
import itertools
import json
from math import isfinite
from statistics import median
from hashlib import sha256

from guard import strict
from library import HERE, ROOT
from report import summarize, SCENARIOS, NOMINAL, COLUMNS
from map_cells import render, miter, MODES, TASKS, METHODS
from chip import mapping


def rows(path):
    with path.open(newline="") as f:
        reader = csv.DictReader(f, strict=True)
        if not reader.fieldnames or len(reader.fieldnames) != len(
            set(reader.fieldnames)
        ):
            raise ValueError("ambiguous table")
        result = list(reader)
        if any(None in r or None in r.values() for r in result):
            raise ValueError("malformed table")
        return result


def sha(data):
    return sha256(data).hexdigest()


def checked_table(folder):
    data = rows(folder / "corners.csv")
    if list(data[0]) != COLUMNS:
        raise ValueError("column drift")
    for r in data:
        for k in COLUMNS[4:]:
            value = float(r[k])
            if not isfinite(value) or (k != "hold_margin_ps" and value < 0):
                raise ValueError("invalid numeric field")
            if k in (
                "clipped",
                "lookups",
                "cells",
                "setup_path_clips",
                "hold_path_clips",
            ):
                if int(r[k]) != value:
                    raise ValueError("non-integer field")
                value = int(value)
            r[k] = value
        if (
            r["cells"] == 0
            or r["lookups"] == 0
            or r["area_um2"] <= 0
            or not r["setup_path_clips"] + r["hold_path_clips"]
            <= r["clipped"]
            <= r["lookups"]
        ):
            raise ValueError("inconsistent cell data")
    expected = strict((folder / "sensitivity.json").read_text())
    digest = expected.pop("paths_sha256")
    if len(bytes.fromhex(digest)) != 32 or expected != summarize(data):
        raise ValueError("score replay")
    cert = strict((folder / "proofs.json").read_text())
    cases = {}
    for r in cert["cases"]:
        t, m, mode = key = (r["task"], r["method"], r["mapper"])
        if (
            key in cases
            or r["proof"] != "pass"
            or r["rtl"] != sha(render(t, m).encode())
            or r["proof_input"] != sha(miter(t).encode())
            or len(bytes.fromhex(r["net_sha256"])) != 32
        ):
            raise ValueError("invalid proof metadata")
        cases[key] = r
    if set(cases) != set(itertools.product(TASKS, METHODS, MODES)):
        raise ValueError("proof frame")
    table = {}
    for r in data:
        key = (r["task"], r["method"], r["mapper"])
        if cases[key]["cells"] != r["cells"]:
            raise ValueError("cell count drift")
        table[*key, r["scenario"]] = r
    return table


def reversals(pairs):
    counts = {
        "pairs": 0,
        "ties": 0,
        "same": 0,
        "reversed": 0,
        "both_margins_over_1pct": 0,
    }
    for a, b, c, d in pairs:
        counts["pairs"] += 1
        if a == b or c == d:
            counts["ties"] += 1
        elif (a - b) * (c - d) < 0:
            counts["reversed"] += 1
            if abs(a - b) > 0.01 * min(a, b) and abs(c - d) > 0.01 * min(c, d):
                counts["both_margins_over_1pct"] += 1
        else:
            counts["same"] += 1
    return counts


def clipping(table):
    result = {}
    for name, modes in (("default", ["standard"]), ("two_scripts", MODES)):
        by_condition = {}
        for other in SCENARIOS:
            if other == NOMINAL:
                continue
            pairs = []
            for task in TASKS:
                for a, b in itertools.combinations(
                    itertools.product(METHODS, modes), 2
                ):
                    pairs.append(
                        [table[task, *m, s] for s in (NOMINAL, other) for m in (a, b)]
                    )
            by_condition[other] = {}
            for k in (None, "setup_path_clips", "clipped"):
                values = [
                    tuple(r["required_ps"] for r in p)
                    for p in pairs
                    if k is None or all(r[k] == 0 for r in p)
                ]
                by_condition[other][("all" if k is None else "zero_" + k)] = reversals(
                    values
                )
        result[name] = by_condition
    return result


def selected(table):
    # Compare the *same* isolated mapping estimates on two choice sets.
    # The integrated lane mapping remains a different experiment.
    selected = strict((ROOT / "data/selection.json").read_text())
    labels = mapping(selected)
    rows = strict((ROOT / "data/asic/map.json").read_text())["banks"]
    by_lane = {r["lane"]: r["pin_sensitive_hash"] for r in rows}
    names = {}
    for n in range(2, 14):
        names.setdefault(labels[n], []).append([n, by_lane[n]])
    if len(names) != 6 or any(len(v) != 2 for v in names.values()):
        raise ValueError("lane pairing")
    oracle = {}
    for t in selected:
        all_choices = [(m, k) for k in MODES for m in METHODS]
        actual = [
            (m, k) for m, k in all_choices if k == "standard" and f"{t}_{m}" in names
        ]

        def delay(entry, task=t):
            return table[task, *entry, NOMINAL]["required_ps"]

        report = {}
        for scope, choices in (
            ("pilot_methods", actual),
            ("standard_all", all_choices[: len(METHODS)]),
            ("both", all_choices),
        ):
            win = min(choices, key=delay)
            report[scope] = dict(
                choice="/".join(win),
                required_ps=delay(win),
                regret_of_best_in_pilot=round(
                    min(map(delay, actual)) / delay(win) - 1, 7
                ),
            )
        oracle[t] = report
    return {
        "realized_bank_digests": names,
        "identical_mapped_pairs": sum(v[0][1] == v[1][1] for v in names.values()),
        "tt_0_isolated_oracles": oracle,
    }


def cross(table):
    routed = rows(ROOT / "data/train.csv") + rows(ROOT / "data/test.csv")
    if len(routed) != 56:
        raise ValueError("wrong FPGA row count")
    for r in routed:
        if (
            median(float(r[f"seed_{seed}_ps"]) for seed in (11, 29, 47))
            != float(r["route_ps"])
            or sha(render(r["task"], r["method"]).encode()) != r["rtl_sha256"]
        ):
            raise ValueError("wrong seed summary or RTL")
    result = {}
    for predictor in ("ticks", "depth", "route_ps"):
        pairs = []
        for t in TASKS:
            for a, b in itertools.combinations(
                [r for r in routed if r["task"] == t], 2
            ):
                pairs.append(
                    [float(a[predictor]), float(b[predictor])]
                    + [
                        table[t, r["method"], "standard", NOMINAL]["required_ps"]
                        for r in (a, b)
                    ]
                )
        result[predictor] = reversals(pairs)
    return result


def main():
    folder = HERE / "results"
    table = checked_table(folder)
    result = {
        "tier": "derived_sensitivity_not_measurements",
        "table_rows": len(table),
        "sensitivity": clipping(table),
        "pilot": selected(table),
        "versus_isolated_tt0": cross(table),
    }
    target = folder / "contrasts.json"
    payload = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if target.exists() and target.read_text() != payload:
        raise ValueError("changed contrast summary")
    if not target.exists():
        target.write_text(payload)
    print("Verified 112 mapping records and", len(table), "scenario rows")
    print("Realized identical pairs", result["pilot"]["identical_mapped_pairs"])
    print("Oracles", result["pilot"]["tt_0_isolated_oracles"])
    print("Cross-stage comparisons", result["versus_isolated_tt0"])
    print("Typical plus 3 fF", result["sensitivity"]["two_scripts"]["tt_3"])


if __name__ == "__main__":
    main()
