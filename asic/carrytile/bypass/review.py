"""Audit all E paths twice. Neither reader interprets a timing report as a measurement.

The first reader repeats the complete base, isolated-gate and tap checks.
The second reads start and end registers, path polarity, arrival and required
time directly from OpenSTA. The small table is sufficient to replay the
ranking, without fetching the full source-path reports.
"""

import argparse
import base64
import csv
import io
import json
import os
import struct
import subprocess
import tempfile
import zlib
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from asic.recurrence import archives
from characterization.library import verify
from manufacturing.records import REPOSITORY, digest, formatted, require

from ..density78 import placement
from . import carrier, design, project, routed

HOME = design.HERE / "records"
REV = "80f0230fa1323a094c51c85144b5ba722f925182"
RUNS = {
    "carrytile": (
        "feedback-lane",
        "52121767559",
        "9328216c6ce0f26191be4718a60b48df5e63a791",
    ),
    "carryfliptile": (
        "feedback-lane-exchange",
        "52121782408",
        "aab9653e4e25e1507b2595b47b1a892ef23e55bd",
    ),
}
JOBS = {
    "carrytile-tagged": 161152798862,
    "carrytile-matched": 161152818864,
    "carryfliptile-tagged": 161152837863,
    "carryfliptile-matched": 161152852635,
}
PREFIX = "audit/carryline-reports/"
LABELS = ("ff", "tt", "ss")
QUERIES = ("arithmetic-0", *(f"bypass-{i}" for i in range(4)))
SIGNS = ("rise", "fall")
FIELDS = (
    "mode",
    "corner",
    "query",
    "launch",
    "lane",
    "bit",
    "end_initial",
    "arrival_s",
    "required_s",
    "slack_s",
    "period_fs",
)
PERIOD = 125_000_000


@contextmanager
def detached(commits):
    """Keep downloaded evidence out of the user's Git object store."""
    with tempfile.TemporaryDirectory(prefix="sv-check-") as directory:
        subprocess.run(["git", "init", "-q", "--bare", directory], check=True)
        with patch.dict(os.environ, {"GIT_DIR": directory}):
            subprocess.run(
                ["git", "fetch", "--no-tags", REPOSITORY + ".git", *commits], check=True
            )
            yield


def delivered(mode):
    raw = zlib.decompress((HOME / (mode + "-delivery.json.z")).read_bytes())
    doc = json.loads(raw)
    order, _ = project.split(mode)
    names = ["default", "neural"]
    if order == "carryfliptile":
        names.reverse()
    require(
        raw == formatted(doc)
        and doc["pin"] == routed.selection()[mode]
        and doc["mode"] == mode
        and doc["projects"] == routed.LOCK
        and doc["methods"] == names
        and doc["decision"] == "HOLD"
        and doc["physical"]
        is doc["approved_for_submission"]
        is doc["qualified_for_hardware"]
        is False,
        "wrong delivery",
    )
    return doc


def binary32(x):
    return struct.unpack(">f", struct.pack(">f", float(x)))[0]


def reconstruct(arrival, required, slack):
    """The three printed times round-trip to single precision separately.

    Subtract before rounding to femtoseconds. For a loser at a 50 ps
    decision boundary, even 1 fs must not silently change the outcome.
    """
    a, b, s = (Decimal(x) for x in (arrival, required, slack))
    require(all(v.is_finite() and 0 < v < 1 for v in (a, b, s)), "invalid time")
    require(
        a < b and binary32(binary32(b) - binary32(a)) == binary32(s),
        "inconsistent reported slack",
    )
    return PERIOD - round(s * 10**15)


def independent(doc, packet):
    """Read 640 lane endpoints, bypassing the routing reader and its period helper."""
    source = doc["registers"]["source"] + "/Q"
    registers = doc["registers"]["state"]
    edge = {"^": 0, "v": 1, "rise": 0, "fall": 1, "r": 0, "f": 1}
    for name in QUERIES:
        items = packet["views"][name]["reports"]
        for launch in SIGNS:
            for lane in (0, 1):
                report = items[f"lane_{lane}_{launch}.json"]
                raw = zlib.decompress(base64.b64decode(report, validate=True))
                checks = json.loads(raw, parse_float=Decimal)["checks"]
                targets = {registers[lane * 32 + j] + "/D": j for j in range(32)}
                require(
                    len(checks) == 32
                    and {r["endpoint"] for r in checks} == set(targets),
                    "missing endpoint",
                )
                for r in sorted(checks, key=lambda r: targets[r["endpoint"]]):
                    start, end = r["source_path"][0], r["source_path"][-1]
                    require(
                        r["type"] == "check"
                        and r["path_type"] == "max"
                        and r["source_clock"] == r["target_clock"] == "clk"
                        and r["source_clock_edge"] == r["target_clock_edge"] == "rise"
                        and r["startpoint"] == source == start["pin"]
                        and end["pin"] == r["endpoint"]
                        and edge[start["sv_transition"]] == SIGNS.index(launch)
                        and r["data_arrival_time"] == end["arrival"],
                        "wrong clock or endpoint",
                    )
                    a, b, s = (
                        str(r[k])
                        for k in ("data_arrival_time", "required_time", "slack")
                    )
                    period = reconstruct(a, b, s)
                    yield (
                        doc["mode"],
                        packet["corner"],
                        name,
                        launch,
                        lane,
                        targets[r["endpoint"]],
                        edge[end["sv_transition"]],
                        a,
                        b,
                        s,
                        period,
                    )


def encode(rows):
    f = io.StringIO(newline="")
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(FIELDS)
    writer.writerows(rows)
    return f.getvalue().encode("ascii")


def read(blob):
    obj = zlib.decompressobj()
    raw = obj.decompress(blob, 2_000_000)
    require(obj.eof and not obj.unused_data, "bad endpoint stream")
    table = csv.reader(io.StringIO(raw.decode("ascii")))
    require(tuple(next(table)) == FIELDS, "endpoint columns")
    rows = [(*r[:4], *map(int, r[4:7]), *r[7:10], int(r[10])) for r in table]
    require(encode(rows) == raw, "noncanonical endpoints")
    return rows


def evaluate(mode, corner, rows):
    _, variant = project.split(mode)
    expected = [
        (mode, corner, q, d, lane, bit)
        for q in QUERIES
        for d in SIGNS
        for lane in range(2)
        for bit in range(32)
    ]
    require([r[:6] for r in rows] == expected, "endpoint identities or order")
    methods = delivered(mode)["methods"]
    arithmetic = {m: 0 for m in methods}
    mismatches = [0] * 4
    for _, _, q, d, lane, bit, polarity, arrival, required, slack, period in rows:
        require(
            0 < period < PERIOD
            and polarity in (0, 1)
            and period == reconstruct(arrival, required, slack),
            "period or direction",
        )
        if q == "arithmetic-0":
            m = methods[lane]
            arithmetic[m] = max(arithmetic[m], period)
        else:
            mask = int(q[-1])
            invert = variant == "matched" and bool((mask >> lane) & 1)
            mismatches[mask] += polarity != int((d == "fall") ^ invert)
    delta = arithmetic["default"] - arithmetic["neural"]
    pick = methods[0]
    regret = arithmetic[pick] - min(arithmetic.values())
    margin = arithmetic[methods[1]] - arithmetic[pick]
    return {
        "cost_fs": arithmetic,
        "default_minus_neural_fs": delta,
        "expected_lower": pick,
        "excess_period_fs": regret,
        "margin_fs": margin,
        "over_50ps": margin > 50_000,
        "contrary_end_directions": mismatches,
        "endpoint_sha256": digest(encode(rows)),
    }


def check_header(order, receipt):
    job, run, commit = RUNS[order]
    header = archives.check(receipt, job)
    pin = receipt["pin"]
    require(
        pin["commit"] == commit
        and pin["run"] == run
        and header["head_sha"] == REV
        and pin["manifest_sha256"] == digest(formatted(header)),
        "timing provenance",
    )
    names = {"bypass-pins.json", "bypass-review.json"}
    for mode in routed.selection(order):
        names.add(mode + "-delivery.json")
        names.update(mode + "-" + c + "-raw.json" for c in LABELS)
        require(
            header["files"][PREFIX + mode + "-delivery.json"]
            == digest(formatted(delivered(mode))),
            "different delivery",
        )
    require(set(header["files"]) == {PREFIX + n for n in names}, "timing inventory")
    return header


def collect(order):
    stage, run, commit = RUNS[order]
    receipt, files = archives.seal(run, commit, stage)
    check_header(order, receipt)
    pins = routed.selection(order)
    require(files[PREFIX + "bypass-pins.json"] == formatted(pins), "crossed builds")
    original = json.loads(files[PREFIX + "bypass-review.json"])
    require(
        original["pins"] == pins
        and original["order"] == order
        and original["physical"] is original["approved"] is False
        and original["registration"] == routed.SOURCE
        and original["registry"] == routed.PINS
        and original["projects"] == routed.LOCK
        and original["decision"] == "HOLD"
        and not original["failures"]
        and original["evidence"] == "extracted_model"
        and len(original["timing"]) == 6,
        "invalid run",
    )
    rows = []
    passed = []
    for m in pins:
        doc = delivered(m)
        for c in LABELS:
            name = m + "-" + c
            packet = json.loads(files[PREFIX + name + "-raw.json"])
            first = routed.decode(doc, c, packet)
            require(first == original["timing"][name], "timing replay")
            subset = list(independent(doc, packet))
            second = evaluate(m, c, subset)
            require(
                second["cost_fs"] == first["arithmetic_fs"]
                and second["default_minus_neural_fs"] == first["direct_minus_neural_fs"]
                and second["margin_fs"] == first["predicted_margin_fs"]
                and second["over_50ps"] is first["strict_margin_over_50ps"]
                and second["contrary_end_directions"]
                == [
                    len(first["bypass"][str(k)]["contrary_end_directions"])
                    for k in range(4)
                ],
                "divergent endpoint readers",
            )
            rows.extend(subset)
            if c == "tt":
                passed.append(second["over_50ps"])
            print(
                m,
                c,
                second["default_minus_neural_fs"],
                second["contrary_end_directions"],
                flush=True,
            )
    require(
        original["all_listed_timing_predictions_met"] is all(passed),
        "wrong joint outcome",
    )
    return receipt, rows


def summarize(rows, receipts):
    scores = {}
    k = 0
    for order in RUNS:
        check_header(order, receipts[order])
        for mode in routed.selection(order):
            scores[mode] = {}
            for c in LABELS:
                scores[mode][c] = evaluate(mode, c, rows[k : k + 640])
                k += 640
    require(k == len(rows) == 7680, "endpoint count")
    tests = [row["tt"] for row in scores.values()]
    return {
        "schema": "sv-e-timing-review-1",
        "evidence": "extracted_model",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "layout_commit": routed.SOURCE,
        "analysis_commit": REV,
        "archive_manifests": {
            k: v["pin"]["manifest_sha256"] for k, v in receipts.items()
        },
        "endpoints": digest(encode(rows)),
        "path_rows": len(rows),
        "scores": scores,
        "typical_matches": sum(r["over_50ps"] for r in tests),
        "typical_joint_prediction_met": all(r["over_50ps"] for r in tests),
        "typical_total_excess_fs": sum(r["excess_period_fs"] for r in tests),
    }


def run(folder, raw, create):
    placement.verify(logs=HOME, pairs={82: (JOBS, carrier)}, home=HOME)
    rows = []
    receipts = {}
    for order in RUNS:
        if raw:
            receipt, subset = collect(order)
            rows.extend(subset)
        else:
            receipt = json.loads((folder / (order + ".json")).read_bytes())
        receipts[order] = receipt
    if not raw:
        rows = read((folder / "endpoints.csv.z").read_bytes())
    result = summarize(rows, receipts)
    docs = {k + ".json": formatted(v) for k, v in receipts.items()}
    docs["comparison.json"] = formatted(result)
    if create:
        require(raw, "raw evidence required")
        design.write(
            folder, {**docs, "endpoints.csv.z": zlib.compress(encode(rows), 9)}
        )
    require(
        read((folder / "endpoints.csv.z").read_bytes()) == rows
        and all((folder / n).read_bytes() == v for n, v in docs.items()),
        "retained comparison differs",
    )
    print(
        len(rows),
        "endpoint paths,",
        result["typical_matches"],
        "of 4 typical forecasts,",
        result["typical_total_excess_fs"],
        "fs summed excess. Model only. HOLD.",
    )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--raw", action="store_true", help="also compare with the two archived runs"
    )
    p.add_argument(
        "--fetch",
        action="store_true",
        help="obtain raw runs in disposable storage and check pinned libraries",
    )
    p.add_argument(
        "--collect", type=Path, help="create a separate record folder from raw archives"
    )
    args = p.parse_args()
    destination = args.collect or HOME / "timing"
    if args.raw or args.fetch or args.collect:
        verify(args.fetch)
    if args.fetch:
        with detached([v[2] for v in RUNS.values()]):
            run(destination, True, bool(args.collect))
    else:
        run(destination, bool(args.raw or args.collect), bool(args.collect))
