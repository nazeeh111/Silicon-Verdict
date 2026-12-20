"""Authenticate all stimulus records and re-evaluate the follow-up questions."""

import argparse
import csv
import json
from collections import Counter
from io import StringIO
from itertools import product

from asic.recurrence import archives
from manufacturing.records import formatted

from . import delivery, stage
from .stage import digest, require

BASE = delivery.RECORDS / "support"
PREFIX = "audit/offset-reports/"
RUN = "50561013579"
SOURCE = "563127080c50e36a52954943cba563ad31e77c5e"
ARCHIVE = "cf5370aad0e47a2971e63d721d91ad625be4e071"
JOB = "feedback-offset-support"
REGISTER = "a6b6a745120fbe6390f1bcc8b935726503fec5ca"
QUESTION = "43fb104d98a2f38f3c98daf17d3bf01988ec847cc2481154f79fca77925f9ece"
EDGES = ("rise", "fall")
CORNERS = ("ff", "tt", "ss")
VIEWS = ("filter", "bypass")


def coverage(index, bypass):
    if index >= 64 or bypass:
        return 32768
    # For each A, multiplication by 25 permutes all 256 bytes of Q.
    # A launch adds or subtracts 21. Count a crossing of either bit boundary.
    period = 2 << (index % 8)
    distance = 21 % period
    return 65536 * min(distance, period - distance) // period


def compare(delta, bounds):
    lower, upper = bounds
    require(lower <= upper and delta != 0, "unresolved static ordering")
    if lower <= 0 <= upper:
        return "unresolved"
    return "same" if lower * delta > 0 else "opposite"


def check_counts(entry, total):
    endpoint, settled, robust = (entry[k] for k in ("endpoint", "settled", "robust"))
    require(endpoint["count"] == total, "arithmetic population")
    for key, limit in (("count", 32768), ("example", 1), ("reference", 32)):
        a, b, c = (row[key] for row in (endpoint, settled, robust))
        require(
            all(type(i) is int for i in (a, b, c)) and 0 <= c <= b <= a <= limit,
            "support not nested",
        )
    for row in (endpoint, settled, robust):
        require(
            (row["first"] is None) == (row["count"] == 0)
            and (row["count"] != 0 or row["sha256"] == digest(bytes(8192))),
            "empty witnesses",
        )


def assess(records):
    counts = {k: Counter() for k in VIEWS}
    orders = {"separate_ps": Counter(), "common_ps": Counter()}
    sample = []
    pairs = []
    joint = []
    records_seen = 0
    for mode, corner in product(delivery.RUNS, CORNERS):
        key = f"{mode}-{corner}-support.json"
        body = records[key]
        timing = delivery.RECORDS / "timing" / f"{mode}-{corner}.rpt"
        doc = json.loads((delivery.RECORDS / (mode + ".json")).read_bytes())
        require(
            body["layout"] == mode
            and body["corner"] == corner
            and body["forecast"] == REGISTER
            and body["pin"] == QUESTION
            and body["approved"] is body["physical"] is False
            and body["schema"] == "sv-offset-excitation-1"
            and body["report_sha256"] == digest(timing.read_bytes())
            and body["sdf_sha256"] == doc["sdf_sha256"][corner],
            "changed sources",
        )
        raw = json.loads(timing.read_bytes())
        for sign in EDGES:
            p = {"layout": mode, "corner": corner, "source_edge": sign}
            states = body["conditions"]
            require(
                states["bypass-" + sign]["taps"] == states["filter-" + sign]["taps"],
                "different control paths",
            )
            for view in VIEWS:
                data = states[view + "-" + sign]
                require(len(data["rows"]) == 80, "endpoint count")
                tally = counts[view]
                for j, v in enumerate(data["rows"]):
                    records_seen += 1
                    require(
                        v["end"] == j and v["fs"] == raw[view][sign][j]["period_fs"],
                        "different timing",
                    )
                    check_counts(v, coverage(j, view == "bypass"))
                    if j >= 64:
                        require(v["robust"]["count"] == 32768, "unprotected tap")
                        continue
                    out = {
                        **p,
                        "view": view,
                        "lane": j // 8,
                        "bit": j % 8,
                        "fs": v["fs"],
                    }
                    for name in ("endpoint", "settled", "robust"):
                        word = v[name]
                        out[name] = word["count"]
                        tally[name] += int(word["count"] > 0)
                        tally[name + "_example"] += word["example"]
                        tally[name + "_panel"] += int(word["reference"] > 0)
                    out["robust_reference"] = v["robust"]["reference"]
                    out["robust_example"] = v["robust"]["example"]
                    sample.append(out)
                selected = data["selected"]
                require(selected["bit7"] == list(range(7, 64, 8)), "bit identity")
                for method in stage.METHODS:
                    owned = {
                        j: v["fs"]
                        for j, v in enumerate(data["rows"][:64])
                        if doc["methods"][j // 8] == method
                    }
                    require(
                        [k for k, v in owned.items() if v == max(owned.values())]
                        == selected[method],
                        "worst path tie",
                    )
                bit = data["joint"]["bit7"]
                check_counts(bit, coverage(7, view == "bypass"))
                worst = data["joint"]["together"]
                joint.append(
                    {
                        **p,
                        "view": view,
                        "bit7_settled": bit["settled"]["count"],
                        "bit7_robust": bit["robust"]["count"],
                        "bit7_reference": bit["robust"]["reference"],
                        "bit7_example": bit["robust"]["example"],
                        "maxima_robust": worst["robust"]["count"],
                        "maxima_settled": worst["settled"]["count"],
                    }
                )
                for label, group in (("bit7", bit), ("together", worst)):
                    for rule in ("settled", "robust"):
                        tally[label + "_" + rule] += int(group[rule]["count"] > 0)
            taps = states["filter-" + sign]["taps"]
            require(
                len(taps["absolute_ps"]) == 16 and len(taps["adjacent"]) == 15,
                "short calibration",
            )
            for j, x in enumerate(taps["adjacent"]):
                a, b = taps["absolute_ps"][j : j + 2]
                y = raw["filter"][sign]
                delta = y[65 + j]["period_fs"] - y[64 + j]["period_fs"]
                require(
                    x["prior_stage"] == 110 + j
                    and x["static_delta_fs"] == delta
                    and [b[0] - a[1], b[1] - a[0]] == x["separate_ps"]
                    and x["separate_ps"][0]
                    <= x["common_ps"][0]
                    <= x["common_ps"][1]
                    <= x["separate_ps"][1],
                    "invalid difference",
                )
                for k, totals in orders.items():
                    totals[compare(delta, x[k])] += 1
                pairs.append({**p, **x})
    require(
        records_seen == 2880
        and len(sample) == 2304
        and len(joint) == 36
        and len(pairs) == 270,
        "coverage",
    )
    wide = [r for r in joint if r["layout"] != "offset"]
    forecasts = {
        "some_missing_filter": any(
            r["bit7_robust"] == 0 for r in wide if r["view"] == "filter"
        ),
        "no_missing_bypass_bit7": all(
            r["bit7_robust"] > 0 for r in wide if r["view"] == "bypass"
        ),
        "no_missing_bypass_any_bit": all(
            r["robust"] > 0
            for r in sample
            if r["view"] == "bypass" and r["layout"] != "offset"
        ),
    }
    primary = [
        v for v in pairs if v["layout"] == "offsetwide" and v["prior_stage"] == 112
    ]
    for key in orders:
        forecasts["earlier_113_" + key] = sum(v[key][1] < 0 for v in primary)
    stream = StringIO()
    w = csv.DictWriter(stream, fieldnames=list(sample[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(sample)
    table = stream.getvalue().encode()
    result = {
        "physical": False,
        "approved": False,
        "timing_source": ARCHIVE,
        "table_sha256": digest(table),
        "summary": counts,
        "questions": forecasts,
        "calibration": orders,
        "fork": [v for v in pairs if v["prior_stage"] == 112],
        "joint": joint,
    }
    return result, table


def inspect(record=False, raw=False, fetch=False):
    require(
        digest((stage.HERE / "excitation.md").read_bytes()) == QUESTION,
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
