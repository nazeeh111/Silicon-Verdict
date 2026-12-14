"""Audit the monitor exercise records and the transistor diagnostics offline."""

import argparse
import json
import re

from manufacturing import monitor
from manufacturing import monitor_devices as dev
from manufacturing.records import digest, formatted, require

from ..study import BANKS
from . import activation, physical, receipts, screen


def check_directions(doc, implementation):
    require(
        doc["physical"] is doc["approved_for_use"] is False
        and doc["gds_sha256"] == implementation["gds_sha256"]
        and doc["netlist_sha256"] == implementation["netlist_sha256"]
        and doc["reference"] == activation.WORKLOAD
        and doc["plan"] == activation.PLAN,
        "wrong source or stage",
    )
    vectors = set()
    claims = 0
    counts = {}
    all_rows = {}
    require(set(doc["directions"]) == set(screen.CORNERS), "timing views")
    for c, report in doc["directions"].items():
        require(
            len(report["edges"]) == 96
            and all(re.fullmatch("[01]+", s) for s in report["edges"])
            and not report["second_report_differences"],
            "disputed path",
        )
    for row in doc["results"]:
        corner, lane = row["corner"], row["lane"]
        require(
            row["dispute"] is None
            and lane in range(2, 14)
            and 0 <= row["workload_count"] <= 383
            and 0 <= row["single_count"] <= 65536
            and all(type(row[k]) is bool for k in ("robust", "settled", "direction"))
            and bool(row["single_count"])
            == row["robust"]
            == (row["witness"] is not None)
            and (not row["workload_count"] or row["robust"])
            and row["robust"] <= row["settled"] <= row["direction"],
            "invalid path result",
        )
        require(
            (corner, lane) not in all_rows
            and implementation["timing"][corner]["held"]["worst_pins"][
                f"capture_{lane:02d}"
            ]["max"][1]
            == row["endpoint"],
            "different endpoint or tie: review all ties",
        )
        all_rows[corner, lane] = row["robust"]
        if row["robust"]:
            a, b, x, y = row["witness"]
            require(
                ((a ^ x) + 256 * (b ^ y)) == (1 << row["launch_bit"]),
                "not a single launch bit",
            )
            vectors.add(tuple(row["witness"]))
            claims += 1
    require(
        set(all_rows) == {(c, i) for c in screen.CORNERS for i in range(2, 14)},
        "missing limiting endpoint",
    )
    for row in doc["pairs"]:
        pair, c = tuple(row["lanes"]), row["corner"]
        valid = all(all_rows[c, k] for k in pair)
        require(
            (pair, c) not in counts
            and row["individually"] is valid
            and not row["disputed"]
            and row["same_pair"] is (row["witness"] is not None)
            and (valid or not row["same_pair"]),
            "incorrect shared transition",
        )
        counts[pair, c] = row["same_pair"]
        if row["same_pair"]:
            vectors.add(tuple(row["witness"]))
            claims += 2
    require(
        set(counts)
        == {(pair, c) for bank in BANKS for pair in bank for c in screen.CORNERS},
        "missing comparison",
    )
    for v in vectors:
        require(
            len(v) == 4
            and all(type(i) is int and 0 <= i <= 255 for i in v)
            and v[:2] != v[2:],
            "invalid witness",
        )
    s = doc["simulation"]
    require(
        s["netlist_sha256"] == doc["netlist_sha256"]
        and s["deliberate_polarity_fault"] == "detected"
        and s["claims"] == claims
        and s["vectors"] == len(vectors) > 0
        and s["value_checks"] == 48 * len(vectors)
        and min(s["switching_pins"], s["side_pins"]) > 0,
        "uncut gate test",
    )
    require(
        formatted(doc["screen"])
        == formatted(
            activation.summarize(implementation, doc["results"], doc["pairs"])
        ),
        "decision mismatch",
    )
    return [
        sum(r[k] for r in doc["results"]) for k in ("direction", "settled", "robust")
    ] + [
        sum(r["individually"] for r in doc["pairs"]),
        sum(counts.values()),
        sum(bool(r["workload_count"]) for r in doc["results"]),
        len(vectors),
    ]


def check_exercise(revised, raw=False, fetch=False):
    activation.check_program()
    refs = receipts.sources("exercise", raw, fetch)
    cases = {}
    for name, p in physical.TRIALS.items():
        for key in ("binary", "johnson"):
            fn = name + "-" + key + ".json"
            d = receipts.read(refs, receipts.ROOTS["exercise"] / fn, fn)
            require(d["name"] == name and d["monitor"] == key, "wrong study label")
            original = json.loads(p.PUBLIC.read_bytes())
            v = original if key == "binary" else revised[name]
            summary = check_directions(d, v)
            if raw or fetch:
                _, bound, _, _, reports = activation.assets(name, key, fetch)
                require(
                    bound == v
                    and all(
                        digest(reports[c]) == d["directions"][c]["json_sha256"]
                        for c in screen.CORNERS
                    ),
                    "different timing request",
                )
            print(
                name,
                key,
                "direction, settled, stable, both, joint, workload, vectors",
                *summary,
            )
            cases[name, key] = d
    require(not refs, "unknown proof")
    return cases


def check_devices(revised, raw=False, fetch=False):
    require(digest(dev.PLAN.read_bytes()) == dev.POLICY, "different policy")
    refs = receipts.sources("devices", raw, fetch)
    for key in dev.PROFILES:
        name = key.removeprefix("monitor_")
        base = monitor.STORE / name / "devices"
        reports = {
            k: receipts.read(refs, base / (k + ".json"), key + "/" + k + ".json")
            for k in dev.FILES
        }
        layout = (
            monitor.inspect(name, fetch)[1][dev.devices.GDS] if raw or fetch else None
        )
        dev.devices.check(
            revised[name], *(reports[k] for k in dev.devices.FILES), label=key
        )
        dev.fill.verify_result(base, layout, base, key, dev.PLAN)
    require(not refs, "unrecognized diagnostic")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    opts = cli.parse_args()
    revised = monitor.validated()
    check_exercise(revised, opts.raw, opts.fetch)
    check_devices(revised, opts.raw, opts.fetch)
