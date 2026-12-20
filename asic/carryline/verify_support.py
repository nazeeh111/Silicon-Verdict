"""Authenticate all stimulus records and re-evaluate the follow-up questions."""

import argparse
import csv
import json
from collections import Counter
from io import StringIO
from itertools import product

from asic.recurrence import archives
from manufacturing.records import formatted

from . import assess as sta
from . import delivery, stage
from .stage import digest, require

BASE = delivery.RECORDS / "support"
PREFIX = "audit/carryline-reports/"
RUN = "50571433158"
SOURCE = "533fe82e14a88b3db0d4fb235a847aa64cfb59cf"
ARCHIVE = "1b57f93d12c0992a7335a9d9f69313db74973d24"
JOB = "feedback-carry-support"
CORNERS = ("ff", "tt", "ss")
EDGES = ("rise", "fall")
VIEWS = ("arithmetic", "bypass")
WIDTH = 1 << 32
TOTAL = WIDTH * WIDTH
ALL = (1 << 68) - 1
MASK = WIDTH - 1


def n(field):
    val = field["count"]
    require(
        type(val) is str and val.isdigit() and str(int(val)) == val,
        "decimal population",
    )
    return int(val)


def check_counts(entry, expected):
    last = TOTAL
    prior = ALL
    bound = WIDTH
    for label in ("endpoint", "settled", "robust"):
        row = entry[label]
        count = n(row)
        require(len(row["panel_mask"]) == 17, "panel")
        observed = int(row["panel_mask"], 16)
        require(
            0 <= count <= last
            and observed & prior == observed
            and 0 <= row["complement"] <= min(bound, count),
            "support not nested",
        )
        require(
            row["reference"] == (observed & MASK).bit_count()
            and row["stress"] == ((observed >> 32) & MASK).bit_count()
            and row["examples"] == (observed >> 64).bit_count(),
            "panel total",
        )
        require(count or not observed, "empty count")
        example = row["example"]
        require((example is None) == (count == 0), "witness missing")
        if example is not None:
            require(
                len(example) == 2
                and all(type(q) is int and 0 <= q < WIDTH for q in example)
                and (not row["complement"] or example[0] ^ example[1] == MASK),
                "witness value",
            )
        if label == "endpoint":
            require(
                count == expected
                and row["complement"] == WIDTH
                and observed >> 32 == (1 << 36) - 1,
                "endpoint count",
            )
        last, prior, bound = count, observed, row["complement"]


def classify(delta, bounds):
    lo, hi = bounds
    require(lo <= hi, "bounds")
    if not delta or lo <= 0 <= hi:
        return "unresolved"
    return "match" if lo * delta > 0 else "different"


def assess(records):
    totals = {k: Counter() for k in VIEWS}
    counts = Counter()
    scans = []
    signs = {}
    unsupported = []
    shared = ALL >> 32
    tap_min = []
    intervals = Counter()
    for mode, c in product(delivery.RUNS, CORNERS):
        data = records[f"{mode}-{c}-support.json"]
        doc = json.loads((delivery.RECORDS / (mode + ".json")).read_bytes())
        timing = (sta.PANEL / f"{mode}-{c}.rpt").read_bytes()
        detail = json.loads(timing)
        require(
            data["schema"] == "sv-carryline-support-1"
            and data["layout"] == mode
            and data["corner"] == c
            and data["questions"] == stage.PLAN
            and data["physical"] is data["approved"] is False
            and data["net_sha256"] == doc["net_sha256"]
            and data["summary"] == digest(timing)
            and data["sdf"] == doc["sdf_sha256"][c],
            "wrong model",
        )
        require(
            set(data["conditions"]) == {v + "-" + s for v, s in product(VIEWS, EDGES)},
            "incomplete settings",
        )
        for edge in EDGES:
            pick = data["conditions"]["arithmetic-" + edge]
            calibration = pick["taps"]
            require(
                calibration == data["conditions"]["bypass-" + edge]["taps"]
                and len(calibration["adjacent"]) == 15,
                "wrong taps",
            )
            taps = [q["period_fs"] for q in detail["arithmetic"][edge][256:]]
            for i, p in enumerate(calibration["adjacent"]):
                delta = taps[i + 1] - taps[i]
                require(
                    delta == p["static_delta_fs"] and p["prior_stage"] == 110 + i,
                    "tap alignment",
                )
                tap_min.append(delta)
                for field in ("separate_ps", "common_ps"):
                    intervals[field + "_" + classify(delta, p[field])] += 1
            for method in stage.PROGRAMS:
                high = max(
                    r["fs"]
                    for r in pick["rows"][:256]
                    if doc["methods"][r["end"] // 32] == method
                )
                counts[
                    "above_last"
                    if high > taps[-1]
                    else "below_first"
                    if high < taps[0]
                    else "inside"
                ] += 1
            if c == "tt" and edge == "rise":
                shared &= int(pick["joint"]["bit31"]["robust"]["panel_mask"], 16) >> 32
            for view in VIEWS:
                ref = detail[view][edge]
                r = data["conditions"][view + "-" + edge]
                require(len(r["rows"]) == len(ref) == 272, "endpoint completeness")
                for j, (row, raw) in enumerate(zip(r["rows"], ref, strict=True)):
                    require(
                        row["end"] == raw["end"] and row["fs"] == raw["period_fs"],
                        "timing join",
                    )
                    expected = (
                        TOTAL if view == "bypass" or j >= 256 else TOTAL >> (j % 32)
                    )
                    check_counts(row, expected)
                    robust = n(row["robust"])
                    if j >= 256:
                        require(robust == TOTAL, "unreachable tap")
                        continue
                    if view == "arithmetic":
                        require(n(row["settled"]) <= expected // 2, "direction count")
                    stats = totals[view]
                    stats["paths"] += 1
                    stats["matched"] += int(n(row["settled"]) > 0)
                    stats["robust"] += int(robust > 0)
                    stats["reference"] += int(row["robust"]["reference"] > 0)
                    stats["stress"] += int(row["robust"]["stress"] > 0)
                    if not robust:
                        unsupported.append([mode, c, view, edge, j])
                    scans.append(
                        {
                            "layout": mode,
                            "corner": c,
                            "view": view,
                            "launch": edge,
                            "lane": j // 32,
                            "bit": j % 32,
                            "method": doc["methods"][j // 32],
                            "end_edge": ("rise", "fall")[int(raw["end_direction"])],
                            "period_fs": row["fs"],
                            "toggle": expected,
                            "direction": n(row["settled"]),
                            "robust": robust,
                            "complement": row["robust"]["complement"],
                            "panel_mask": "0x" + row["robust"]["panel_mask"],
                        }
                    )
                joint = r["joint"]["bit31"]
                check_counts(joint, TOTAL if view == "bypass" else 2 * WIDTH)
                codes = [int(q["end_direction"]) for q in ref[31:256:32]]
                for entry in r["rows"][31:256:32]:
                    if view == "arithmetic":
                        counts["bit31_full_direction"] += int(
                            n(entry["robust"]) == WIDTH
                        )
                stats["bit31_joint"] += int(n(joint["robust"]) > 0)
                stats["joint_maxima"] += int(n(r["joint"]["together"]["robust"]) > 0)
                signs[f"{mode}/{c}/{edge}/{view}"] = {
                    "directions": codes,
                    "joint": joint["robust"],
                    "maxima": r["joint"]["together"]["robust"],
                }
    require(
        len(scans) == 6144
        and len(tap_min) == 180
        and sum(counts[k] for k in ("inside", "above_last", "below_first")) == 48,
        "census",
    )
    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(scans[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(scans)
    csv_table = stream.getvalue().encode()
    result = {
        "schema": "sv-carryline-observability-1",
        "physical": False,
        "approved": False,
        "verdict": "HOLD",
        "summary": totals,
        "unsupported": unsupported,
        "per_setting": signs,
        "table_sha256": digest(csv_table),
        "questions": {
            "same_registered_complement_typical_rise": bool(shared),
            "shared_mask": f"{shared:09x}",
        },
        "calibration": {
            "smallest_step_fs": min(tap_min),
            "sdf": intervals,
            "counts": counts,
        },
    }
    return result, csv_table


def inspect(record=False, raw=False, fetch=False):
    require(
        digest((stage.HERE / "plan.md").read_bytes()) == stage.PLAN,
        "changed follow-up",
    )
    names = [f"{m}-{c}-support.json" for m, c in product(delivery.RUNS, CORNERS)]
    if record:
        receipt, files = archives.seal(RUN, ARCHIVE, JOB)
        reports = {k: json.loads(files[PREFIX + k]) for k in names}
    else:
        reports, receipt = archives.read(JOB, names, prefix=PREFIX, root=BASE)
        if raw or fetch:
            archives.raw(receipt, JOB, fetch)
    require(
        receipt["pin"]["commit"] == ARCHIVE
        and receipt["pin"]["run"] == RUN
        and receipt["manifest"]["head_sha"] == SOURCE
        and set(receipt["manifest"]["files"]) == {PREFIX + n for n in names},
        "capture identity",
    )
    results, csv_table = assess(reports)
    if record:
        archives.retain(receipt, JOB, files, names, prefix=PREFIX, root=BASE)
    for name, data in (
        ("support.json", formatted(results)),
        ("support.csv", csv_table),
    ):
        p = delivery.RECORDS / name
        if record:
            with p.open("xb") as fd:
                fd.write(data)
        require(p.read_bytes() == data, "stale transition score")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    group.add_argument("--raw", action="store_true")
    group.add_argument("--fetch", action="store_true")
    result = inspect(**vars(parser.parse_args()))
    for label in ("summary", "questions", "calibration", "table_sha256"):
        print(label, result[label])
