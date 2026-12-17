"""Build a standalone interactive replay of attainable voltage-label records."""

import argparse
import json
from fractions import Fraction as Q

from manufacturing.records import digest, require

from . import certificate, collect, reader

TARGET = collect.HERE.parents[1] / "docs/edge/data.js"
STUDY = "bccece98f966e1f1400b5061c6410f0e4f05104df768be094112007a5f49f057"


def point(entry, raw, h, table):
    phase = Q(raw["phase_fs"])
    start = Q(entry["start_fs"]) + phase
    bins = raw["bins"]
    rows = entry["edges"]
    rising = []
    for edge in (rows[0], rows[2]):
        samples = []
        for i in range(
            max(0, int((edge[19] - start) // h) - 1), int((edge[81] - start) // h) + 2
        ):
            t = start + i * h
            if edge[19] <= t <= edge[81]:
                a, b = certificate.possible(t, rows)
                require(a <= bins[i] <= b, "unattainable reading")
                if b >= 20 and a < 80:
                    samples.append([i, a, b])
        require(samples, "missing samples")
        rising.append(samples)
    checked = reader.read(bins, h, table)
    require(
        checked["period_fs"] == raw["period_fs"]
        and checked["crossings_fs"] == raw["crossings_fs"],
        "different time reader",
    )
    return {
        "phase": round(phase),
        "reference": [round(row[50] - start) for row in rows[::2]],
        "samples": rising,
        "bounds": raw["period_fs"],
        "bins": bytes(bins).hex(),
    }


def build():
    waves = certificate.inventory()
    offsets, pin = certificate.read(collect.OUT / "calibration.json")
    report, key = certificate.read(collect.OUT / "study.json.gz")
    require(key == STUDY and report["calibration"] == pin, "unknown study")
    records = {}
    buckets = {}
    examples = 0
    for (mode, test, level, q, ch), wave in sorted(waves.items()):
        if level == "d":
            continue
        base = f"{mode}/{test}/{level}/{q}/{ch}"
        assert_key = f"{mode}/{test}/{level}/{q}"
        if assert_key not in buckets:
            old = json.loads(collect.path(mode, test, level).read_bytes())["settings"][
                q
            ]
            receipt, source, hashes = collect.signals.origin(mode, test, level)
            filename = collect.d.slug(mode, test, level, q) + ".json"
            require(
                old["waveform_sha256"] == hashes[filename]
                and source["results"][q]["raw_sha256"] == hashes[filename],
                "unbound waveform",
            )
            buckets[assert_key] = {
                "hash": old["waveform_sha256"],
                "commit": receipt["pin"]["commit"],
                "file": filename,
                "run": receipt["pin"]["run"],
            }
        traces = {}
        for rate in (16, 32, 64):
            data = report["details"][base + "/" + str(rate)]
            require(
                data["covered"]
                and data["status"] in ("pass", "wide")
                and data["missing"] == 0,
                "unverified pulse topology",
            )
            endpoints = [
                point(wave, s, reader.pitch(rate), offsets["offsets_fs"][ch])
                for s in data["extremes"]
            ]
            examples += len(endpoints)
            traces[str(rate)] = {
                "interval": data["period_fs"],
                "cells": data["cells"],
                "attempts": endpoints,
            }
        records[base] = {
            "target": wave["target_fs"],
            "actual": round(wave["edges"][2][50] - wave["edges"][0][50]),
            "shapes": [
                [round(t - row[50]) for t in row.values()] for row in wave["edges"][::2]
            ],
            "extra": data["needed_fs"],
            "rates": traces,
        }
    require(len(buckets) == 24 and len(records) == 48 and examples == 288, "population")
    payload = {
        "evidence": "resampled_simulations_only",
        "approved": False,
        "physical": False,
        "reader_qualified": False,
        "calibration": pin,
        "study": STUDY,
        "offsets": offsets["offsets_fs"],
        "sources": buckets,
        "trials": records,
    }
    return (
        "window.edgeEvidence = "
        + json.dumps(payload, sort_keys=True, separators=(",", ":"))
        + ";\n"
    ).encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    content = build()
    if args.record:
        TARGET.parent.mkdir(exist_ok=True)
        with TARGET.open("xb") as output:
            output.write(content)
    require(TARGET.read_bytes() == content, "browser projection changed")
    print("24 simulations, 144 comparisons and 288 attainable records", digest(content))
