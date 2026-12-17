"""All-phase results on the previously observed 24 short transfers."""

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from itertools import product

from manufacturing.records import digest, formatted, require

from . import calibration, collect, uncertainty

INDEX = collect.OUT / "study.json.gz"
REPORT = collect.OUT / "summary.json"
TABLE = collect.OUT / "comparisons.csv"
OFFSETS = collect.OUT / "calibration.json"
EXAMPLE = collect.OUT / "example.json"


def code(mode, trial, level, q, channel, rate):
    return f"{mode}/{trial}/{level}/{q}/{channel}/{rate}"


def evaluate(data, tables):
    table = {}
    for key, item in sorted(data.items()):
        mode, trial, level, q, channel = key
        if level == "d":
            continue
        wave = calibration.Wave.restore(item) if "veto" not in item else None
        for rate in calibration.RATE:
            name = code(*key, rate)
            base = {
                "target_fs": item["target_fs"],
                "rate": rate,
                "channel": channel,
                "level": level,
                "setting": q,
                "input": trial,
                "layout": mode,
            }
            if wave:
                result = uncertainty.study(
                    wave, tables["offsets_fs"][channel], rate, item["target_fs"]
                )
                table[name] = {**base, **result, "actual_fs": str(wave.period)}
            else:
                table[name] = {**base, "status": "shape", "veto": item["veto"]}
        print(
            mode, trial, level, q, channel, table[code(*key, 16)]["status"], flush=True
        )
    require(len(table) == 144, "different test set")
    return table


def contrast(results, mode, trial, rate):
    """Positive means guaranteed closer at the modeled terminal for both settings."""
    groups = {}
    for letter in ("b", "c"):
        samples = [
            results[code(mode, trial, letter, q, "clk", rate)]
            for q in collect.d.SETTINGS
        ]
        if any("period_fs" not in v for v in samples):
            return {"status": "unresolved"}
        groups[letter] = [x["period_fs"] for x in samples]
        require(
            all(x["target_fs"] == 1532000 for x in samples), "unexpected terminal use"
        )
    t = 1532000
    nearest = min(max(a - t, t - b, 0) for a, b in groups["b"])
    farthest = max(max(abs(a - t), abs(b - t)) for a, b in groups["c"])
    return {
        "status": "separated" if nearest > farthest else "not_certified",
        "fixed_min_error_fs": nearest,
        "inverse_max_error_fs": farthest,
        "guaranteed_lead_fs": nearest - farthest,
    }


def summarize(results):
    entries = {}
    for channel, rate in product(collect.phase.RAILS, calibration.RATE):
        cases = [
            r for r in results.values() if r["channel"] == channel and r["rate"] == rate
        ]
        require(len(cases) == 24, "denominator")
        errors = [v["max_error_fs"] for v in cases if "max_error_fs" in v]
        entries[f"{channel}/{rate}"] = {
            "planned": len(cases),
            "outcomes": dict(Counter(r["status"] for r in cases)),
            "met": sum(x["status"] == "pass" for x in cases),
            "covered": sum(r.get("covered", False) for r in cases),
            "with_bounds": len(errors),
            "cells": sum(v.get("cells", 0) for v in cases),
            "largest_error_fs": max(errors, default=None),
            "needed_fs": max(
                (v["needed_fs"] for v in cases if "needed_fs" in v), default=None
            ),
        }
    comparisons = {
        f"{m}/{s}/{r}": contrast(results, m, s, r)
        for m, s, r in product(collect.d.PROGRAMS, collect.d.TRIALS, calibration.RATE)
    }
    return {
        "groups": entries,
        "primary": "met" if entries["pad/16"]["met"] == 24 else "refuted",
        "inverse_vs_fixed": comparisons,
    }


def diagnostics(results):
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    fields = (
        "layout",
        "input",
        "level",
        "setting",
        "channel",
        "rate",
        "target_fs",
        "actual_fs",
        "status",
        "needed_fs",
        "cells",
        "missing",
        "max_error_fs",
    )
    writer.writerow(["evidence", *fields, "low_fs", "high_fs"])
    for k, r in sorted(results.items()):
        writer.writerow(
            [
                "resampled_simulation",
                *(r.get(s) for s in fields),
                *r.get("period_fs", [None, None]),
            ]
        )
    return stream.getvalue().encode()


def example(results, pin):
    for channel, rate in product(collect.phase.RAILS, calibration.RATE):
        for k, v in sorted(results.items()):
            if v["channel"] == channel and v["rate"] == rate and "extremes" in v:
                return {
                    "channel": channel,
                    "rate": rate,
                    "bins": v["extremes"][1]["bins"],
                    "calibration_sha256": pin,
                }
    return None


def main(record=False):
    data, pin = collect.read()
    require(pin == collect.PIN, "unlocked waveforms")
    tables = calibration.train(data)
    outcomes = evaluate(data, tables)
    analysis = summarize(outcomes)
    ref = {
        "schema": "sv-guard-reanalysis-1",
        "plan": collect.PLAN,
        "input": pin,
        "calibration": digest(formatted(tables)),
        "evidence": "resampled_simulations_only",
        "physical": False,
        "approved": False,
        "reader_qualified": False,
    }
    summary = {**ref, **analysis}
    objects = {
        OFFSETS: formatted(tables),
        REPORT: formatted(summary),
        TABLE: diagnostics(outcomes),
        INDEX: formatted({**ref, "details": outcomes}),
    }
    doc = example(outcomes, ref["calibration"])
    if doc:
        objects[EXAMPLE] = formatted(doc)
    for dest, raw in objects.items():
        if record and not dest.exists():
            with dest.open("xb") as f:
                f.write(gzip.compress(raw, mtime=0) if dest == INDEX else raw)
        stored = dest.read_bytes()
        if dest == INDEX:
            stored = gzip.decompress(stored)
        require(raw == stored, f"changed {dest.name}")
        print("Verified", dest.name, digest(raw))
    print(json.dumps(analysis["groups"], sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    main(parser.parse_args().record)
