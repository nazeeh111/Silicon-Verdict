"""Freeze model comparisons from known timings and the earlier simulated bit tests."""

import csv
import json
from functools import lru_cache
from itertools import pairwise
from pathlib import Path

from bench.fourpair import certificate
from bench.fourway import catalog
from bench.model import require, sha
from firmware.fourway import POSITIONS

HERE = Path(__file__).resolve().parent
PROOF = HERE.parents[1] / "asic/controlpreload/records/proof.json"
PROOF_PIN = "b93355ab97733f5fc71177588984651123c2501dabc94fdb944fd108a34829c9"
TRAIN = HERE.parent / "aliases/records/readback.csv"
TRAIN_PIN = "25f44b403a04c63e351fb64fa5bd7d45c3c8343d9e0915d69756840bac3c3f43"
TAGS = ("w00061-3", "w00122-4", "w00534-3", "w03035-3", "w50816-7")
MODES = catalog.LAYOUTS
METHODS = catalog.NAMES
NOMINAL = 250000
POINTS = ("low", "middle", "high")
CONTROLS = ("guard", "sham")
BATCHES = {"check": ("guard", "low", "sham"), "rank": ("middle", "high")}
IDS = "abcde"


def inputs():
    require(
        sha(PROOF) == PROOF_PIN and sha(TRAIN) == TRAIN_PIN, "different forecast inputs"
    )
    doc = json.loads(PROOF.read_bytes())
    suite = doc["results"]["private/order"]["levels"]["robust"]
    require(
        doc["physical"] is doc["approved"] is False
        and tuple(suite["minimum"]) == TAGS
        and min(suite["lead_fs"], suite["control_margin_fs"]) > 50000,
        "different minimum set",
    )
    _, records = certificate.inputs()
    return suite, records


def train(rows):
    """Fit one integral offset to previously published labels."""
    require(
        rows and all(type(k) is int and type(y) is bool for k, y in rows),
        "empty or invalid sample",
    )
    options = {NOMINAL, 0} | {d - q for d, _ in rows for q in (0, 1)}

    def error(shift):
        return sum((d <= shift) != y for d, y in rows)

    fitted = min(options, key=lambda x: (error(x), abs(x - NOMINAL), x))
    return {
        "observations": len(rows),
        "offset_fs": fitted,
        "training_misses": error(fitted),
        "nominal_misses": error(NOMINAL),
        "conservative_misses": error(0),
    }


def historical(records):
    groups = {n: [] for n in METHODS}
    unknown = set()
    seen = set()
    words = set()
    with TRAIN.open(newline="") as stream:
        for row in csv.DictReader(stream):
            tag = catalog.identity(int(row["a"]), int(row["preload"]), 3)
            mode = row["mode"]
            lane = int(row["lane"])
            key = (mode, tag, lane, int(row["period_ps"]))
            require(
                key not in seen and mode in MODES and 6 <= lane <= 13,
                "calibration identity",
            )
            seen.add(key)
            words.add(tag)
            method = METHODS[POSITIONS[mode][lane - 6]]
            require(method == row["method"], "calibration assignment")
            if row["qualified"] != "True" or not row["bit3_correct"]:
                unknown.add(key)
                continue
            require(row["bit3_correct"] in ("True", "False"), "wrong calibration truth")
            groups[method].append(
                (
                    records[tag][mode, "tt", lane] - 1000 * key[-1],
                    row["bit3_correct"] == "True",
                )
            )
    require(
        len(seen) == 192
        and len(unknown) == 16
        and words == set(catalog.ALIASES)
        and words.intersection(TAGS) == {TAGS[0]},
        "calibration cohort",
    )
    return {n: train(items) for n, items in groups.items()}


def program_choices(mode, rows):
    result = {}
    for policy in ("conservative", "nominal", "fitted"):
        table = {}
        for j, name in enumerate(METHODS):
            selected = [n for n, m in enumerate(POSITIONS[mode]) if m == j]
            costs = []
            failures = 0
            for tag in TAGS[1:]:
                probe = rows[tag]
                cols = probe["thresholds_fs"][policy]
                worst = max(cols[k] for k in selected)
                costs.append(worst)
                failures += sum(
                    probe["periods_ps"][level] * 1000 < worst for level in POINTS
                )
            table[name] = {"failed_tests": failures, "worst_fs": max(costs)}
        pick = min(
            METHODS, key=lambda m: (table[m]["failed_tests"], table[m]["worst_fs"], m)
        )
        result[policy] = {"pick": pick, "scores": table}
    return result


@lru_cache(maxsize=1)
def freeze():
    suite, records = inputs()
    model = historical(records)
    vector = catalog.read()["vectors"]
    study = {}
    for mode in MODES:
        roles = [METHODS[i] for i in POSITIONS[mode]]
        context = suite["contexts"][mode + "/tt"]
        costs = context["methods_fs"]
        ordered = sorted(costs, key=costs.get)
        intervals = [
            (costs[a] + costs[b] - 2 * NOMINAL + 1000) // 2000
            for a, b in pairwise(ordered)
        ]
        require(
            len(set(intervals)) == 3 and all(1200 < t < 2400 for t in intervals),
            "pulse grid",
        )
        periods = {
            **dict(zip(POINTS, intervals, strict=True)),
            "guard": 5000,
            "sham": intervals[0],
        }
        probes = {}
        for tag in TAGS:
            row = vector[tag]
            times = [records[tag][mode, "tt", j] for j in range(6, 14)]
            thresholds = {
                "conservative": times,
                "nominal": [t - NOMINAL for t in times],
                "fitted": [
                    t - model[method]["offset_fs"]
                    for method, t in zip(roles, times, strict=True)
                ],
            }
            prediction = {
                p: {
                    level: [t <= period * 1000 for t in columns]
                    for level, period in periods.items()
                }
                for p, columns in thresholds.items()
            }
            probes[tag] = {
                **{k: row[k] for k in ("a", "b", "q", "r", "bit")},
                "held_out_in_calibration": tag != TAGS[0],
                "periods_ps": periods,
                "thresholds_fs": thresholds,
                "bit_predictions": prediction,
            }
        require(
            [
                max(probes[tag]["thresholds_fs"]["conservative"][j] for tag in TAGS)
                for j in range(8)
            ]
            == context["lanes_fs"],
            "different suite limits",
        )
        for j, k in enumerate(POINTS):
            passers = [
                m
                for m in ordered
                if all(
                    probes[t]["bit_predictions"]["nominal"][k][i]
                    for t in TAGS
                    for i, n in enumerate(roles)
                    if n == m
                )
            ]
            require(passers == ordered[: j + 1], "different predicted ordering")
        study[mode] = {
            "roles": roles,
            "predicted_order": ordered,
            "choices": program_choices(mode, probes),
            "probes": probes,
        }
    return {
        "schema": "sv-monitor-forecast-1",
        "evidence": "prospective_simulation_only",
        "approved": False,
        "physical": False,
        "proof": PROOF_PIN,
        "calibration": TRAIN_PIN,
        "calibration_cases": list(catalog.ALIASES),
        "fit": model,
        "assignments": study,
    }
