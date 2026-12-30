"""Replay calibration losses on the public clockplan models. No hardware I/O."""

import argparse
import csv
import io
import json
import zipfile
from fractions import Fraction
from pathlib import Path

from .. import records, sheets
from . import reserve as r

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
APP = ROOT / "output/replication/silicon-verdict-clockplan.pyz"
APP_ID = "df2024d473dc2a5618713962fbd1e73b5c18290759338fbd33a039fafccd67de"
TABLE = HERE / "results.csv"
DEMO = HERE / "examples.json"
# model, import budget, maximum search budget, widths in fs, extra protocol fields
PANELS = {
    "adder": ("adder", 2, 4, (0, 2999, 3000, 50000, 73999, 74000), {"reversal": True}),
    "retained": ("adder", 2, 4, (50000,), {"reversal": True, "keep": (47901000,)}),
    "sampled": (
        "adder",
        2,
        4,
        (0, 50000),
        {"reversal": True, "rate": 16, "guard": 2000},
    ),
    "binary": ("binary", 3, 5, (0, 50000), {"setup_only": True}),
    "signed": ("signed", 3, 6, (0, 50000), {"setup_only": True}),
    "starter": ("starter", 2, 4, (0, 50000), {}),
}
PREVIEW = {
    ("adder", 50000),
    ("adder", 0),
    ("adder", 2999),
    ("adder", 3000),
    ("sampled", 50000),
    ("retained", 50000),
    ("starter", 50000),
}
HEAD = (
    "panel",
    "band_fs",
    "budget",
    "priority",
    "requests_ps",
    "all_weight",
    "before",
    "worst",
    "fixed",
    "cases",
    "fixed_cases",
    "group_hits",
    "forward",
    "reverse",
    "report_sha256",
)


def problem(label, source):
    _, base, _, _, params = PANELS[label]
    protocol = records.Protocol(records.Grid(), **params)
    files = sheets.files(source, protocol, base)
    plan = r.panel(files)
    # Independently regenerate the eligible windows directly from raw lane rows.
    expected = {}
    for trial in records.parse(source):
        candidate = records.predict(trial, protocol)
        intervals = records.windows(candidate, protocol.grid, protocol.delivery)
        if intervals:
            expected[trial.id] = (intervals, trial.weight)
    r.check(plan.jobs == expected, "clockplan table and lane coverage differ")
    return plan


def rows(label, doc):
    total = int(doc["source"]["total_weight"])
    key = r.sha(r.packed(doc))
    counts = doc["search"]
    for cap, options in doc["choices"].items():
        for name in r.LABELS:
            plan = doc["schedules"][options[name]]
            fractions = [
                str(Fraction(int(plan[field]), total))
                for field in ("weight", "minimum_weight", "fixed_weight")
            ]
            settings = " ".join(r.ps(int(x)) for x in plan["requests_fs"])
            yield (
                label,
                doc["band_fs"],
                cap,
                name,
                settings,
                total,
                *fractions,
                len(plan["hits"]),
                len(plan["fixed_cases"]),
                plan["group_hits"],
                counts["forward"],
                counts["reverse"],
                key,
            )


def build():
    raw = APP.read_bytes()
    r.check(r.sha(raw) == APP_ID, "planner version changed")
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(HEAD)
    public = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for label, (model, _, budget, widths, _) in PANELS.items():
            data = problem(label, z.read(f"clockplan/{model}.csv"))
            for width in widths:
                report = r.analyse(data, budget, width)
                lines = list(rows(label, report))
                writer.writerows(lines)
                if (label, width) in PREVIEW:
                    public[label + "-" + str(width)] = report
                print(
                    label,
                    width,
                    report["search"],
                    [row[6:9] for row in lines[-3:]],
                    flush=True,
                )
    return out.getvalue().encode(), r.packed(public)


def check_rows(label, table, data, budget, w):
    """Reconstruct a result from its requests without running either optimizer.

    The two search sizes are attested by the report digest here. Only a full
    run recomputes the search sizes and checks optimality.
    """
    ids = {}
    schedules = {}

    def bind(xs):
        if xs not in ids:
            tag = "s" + str(len(ids))
            ids[xs] = tag
            schedules[tag] = r.describe(data, xs, w)
        return ids[xs]

    original = bind(data.original)
    choices = {}
    for cap in range(len(data.keep), budget + 1):
        choices[str(cap)] = {}
        for priority in r.LABELS:
            row = table[label, str(w), str(cap), priority]
            xs = tuple(map(r.fs, row[4].split()))
            r.check(
                tuple(sorted(set(xs))) == xs
                and set(data.keep) <= set(xs)
                and len(xs) <= cap
                and all(data.menu.contains(x) for x in xs),
                "invalid witness",
            )
            choices[str(cap)][priority] = bind(xs)
    last = table[label, str(w), str(budget), "fixed"]
    doc = {
        "schema": "sv-reserve-1",
        "evidence": "conditional_setup_model",
        **r.HOLD,
        "source": data.source,
        "budget": budget,
        "band_fs": str(w),
        "release": False,
        "original": original,
        "schedules": schedules,
        "choices": choices,
        "search": {
            "cells": len(r.encode(data.jobs, data.menu, data.keep)[0]),
            "forward": r.integer(int(last[12]), 1),
            "reverse": r.integer(int(last[13]), 1),
        },
    }
    for line in rows(label, doc):
        r.check(table[tuple(line[:4])] == list(map(str, line)), "table mismatch")
    return doc


def check_saved():
    """Cheap replay of all public loss tables using the recorded settings."""
    docs = json.loads(DEMO.read_bytes(), object_pairs_hook=r.unique)
    r.check(
        set(docs) == {name + "-" + str(w) for name, w in PREVIEW}, "example inventory"
    )
    lines = TABLE.read_bytes()
    scanned = csv.reader(io.StringIO(lines.decode(), newline=""), strict=True)
    r.check(tuple(next(scanned)) == HEAD, "headers")
    table = {}
    for line in scanned:
        r.check(len(line) == len(HEAD), "outcome row")
        key = tuple(line[:4])
        r.check(key not in table, "duplicate")
        table[key] = line
    expected = {
        (label, str(w), str(cap), priority)
        for label, (_, _, k, widths, opt) in PANELS.items()
        for w in widths
        for cap in range(len(opt.get("keep", ())), k + 1)
        for priority in r.LABELS
    }
    r.check(set(table) == expected, "outcome inventory")
    raw = APP.read_bytes()
    r.check(r.sha(raw) == APP_ID, "planner version changed")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for label, (model, _, budget, widths, _) in PANELS.items():
            data = problem(label, z.read(f"clockplan/{model}.csv"))
            for w in widths:
                rec = check_rows(label, table, data, budget, w)
                name = label + "-" + str(w)
                if name in docs:
                    r.check(r.packed(rec) == r.packed(docs[name]), "different example")
    print("Replayed", len(table), "rows and", len(docs), "interactive examples")
    return table


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    methods = parser.add_mutually_exclusive_group()
    methods.add_argument("--save", action="store_true")
    methods.add_argument("--quick", action="store_true")
    a = parser.parse_args()
    if not a.quick:
        if a.save:
            r.check(
                all(not p.exists() and not p.is_symlink() for p in (TABLE, DEMO)),
                "keep the archived records",
            )
        values = build()
        for p, v in zip((TABLE, DEMO), values, strict=True):
            if a.save:
                with p.open("xb") as f:
                    f.write(v)
            r.check(p.read_bytes() == v, "different " + p.name)
            print(p.name, len(v), r.sha(v))
    check_saved()


if __name__ == "__main__":
    main()
