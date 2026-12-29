"""Compare four fixed methods and sixteen assignment choices on issued ASIC models."""

import argparse
import csv
import io
import json
import zlib
from collections import Counter
from fractions import Fraction
from functools import lru_cache
from itertools import product

from ...model import digest, dumps, loads, require, sha
from ...recording import line
from .. import raw
from . import loss, sampling, trial

HERE = trial.HERE
ROWS = HERE.parent / "estimates" / "probes.csv"
SOURCE = "29dc84d40059d006cffd6311159796997beb3a628bfc15f0bed8c271c6906e7a"
CORNERS = ("ff", "tt", "ss")
ALL = tuple(range(16))
CONTROLS = {"direct": 0, "binary": 10, "skew": 15, "static": 6}
RADII = (0, 25_000)
MAX = 40 * 1024 * 1024


def data():
    body = ROWS.read_bytes()
    require(digest(body) == SOURCE, "probe table changed")
    result = {}
    for row in csv.DictReader(io.StringIO(body.decode("ascii"))):
        key = row["case"], row["corner"]
        require(key not in result, "repeated probe or corner")
        result[key] = tuple(
            tuple(int(row[f"{name}_{method}_fs"]) for method in loss.NAMES)
            for name in loss.LAYOUTS
        )
    tags = sorted({tag for tag, _ in result if tag != "static"})
    require(
        len(tags) == 818 and set(result) == set(product(["static", *tags], CORNERS)),
        "incomplete corpus",
    )
    return result, tags


def groups(tags):
    for corners in (CORNERS, *[(c,) for c in CORNERS]):
        suffix = "all" if len(corners) == 3 else corners[0]
        yield "static/" + suffix, [("static", c) for c in corners]
        yield "pooled/" + suffix, list(product(tags, corners))
    for probe in tags:
        yield probe, [(probe, c) for c in CORNERS]


def contexts(table, keys, radius):
    return tuple(
        (k, tuple((x - radius, x + radius) for x in row))
        for key in keys
        for k, row in enumerate(table[key])
    )


def details(boxes):
    bounds, matrix = loss.differences(boxes)
    decisions = {
        name: loss.recommendations(bounds, matrix, choices)
        for name, choices in (("common", loss.FIXED), ("by_assignment", ALL))
    }
    return {
        "bounds_fs": bounds,
        "max_delta_fs_and_pivot": matrix,
        "recommendations": decisions,
    }


@lru_cache(maxsize=1024)
def small(boxes):
    return details(boxes)


def gap_counts(doc):
    """Compare against subtracting separate extrema on directed distinct choices."""
    counts = Counter()
    max_gain = 0
    for i, j in product(ALL, repeat=2):
        if i == j:
            continue
        counts["ordered_pairs"] += 1
        separate = doc["bounds_fs"][i][1] - doc["bounds_fs"][j][0]
        value = doc["max_delta_fs_and_pivot"][i][j][0]
        require(value <= separate, "separate boxes failed to enclose")
        counts["tightened"] += int(value < separate)
        counts["strict_joint"] += int(value < 0)
        counts["strict_separate"] += int(separate < 0)
        counts["additional_strict"] += int(value < 0 <= separate)
        counts["additional_weak_only"] += int(value == 0 < separate)
        max_gain = max(max_gain, separate - value)
    return counts, max_gain


def compact(doc):
    counts, gain = gap_counts(doc)
    return {
        "bounds_fs": doc["bounds_fs"],
        **doc["recommendations"],
        "directed": dict(counts),
        "largest_tightening_fs": gain,
    }


def forecast(table, probe):
    keys = [(probe, c) for c in CORNERS[:2]]
    nominal = loss.prepare(contexts(table, keys, 0))[1]
    wider = loss.prepare(contexts(table, keys, RADII[-1]))[1]
    base, cautious = loss.choose(nominal, wider, ALL)
    constant, safe = loss.choose(nominal, wider, loss.FIXED)
    policy = {
        "nominal": base,
        "upper": cautious,
        "nominal_common": constant,
        "upper_common": safe,
        **CONTROLS,
    }
    return policy


def cost(probe, policy, slow):
    def slow_loss(p):
        picks = loss.POLICIES[p]
        return max(row[picks[i]] - min(row) for i, row in enumerate(slow))

    return {
        "key": probe,
        **{name + "_policy": p for name, p in policy.items()},
        **{name + "_fs": slow_loss(p) for name, p in policy.items()},
    }


def score(rows):
    base = "nominal"
    result = {}
    for k in (x.removesuffix("_fs") for x in rows[0] if x.endswith("_fs")):
        paired = [(x[k + "_fs"], x[base + "_fs"]) for x in rows]
        result[k] = {
            "mean_fs": str(Fraction(sum(x for x, _ in paired), len(paired))),
            "worst_fs": max(x for x, _ in paired),
            "changed_choice": sum(
                v[k + "_policy"] != v[base + "_policy"] for v in rows
            ),
            "against_nominal": [
                sum(x < y for x, y in paired),
                sum(x == y for x, y in paired),
                sum(x > y for x, y in paired),
            ],
        }
    return result


def transfer(table, tags):
    # Freeze every rule on fast and typical before scoring the slow column.
    pending = {tag: forecast(table, tag) for tag in tags}
    rows = [cost(tag, pending[tag], table[tag, "ss"]) for tag in tags]
    unique = {}
    for row in rows:
        key = tuple(table[row["key"], corner] for corner in CORNERS)
        unique.setdefault(key, row)
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return {
        "selection_corners": ["ff", "tt"],
        "score_corner": "ss",
        "probes": len(rows),
        "unique_tables": len(unique),
        "per_probe": score(rows),
        "per_distinct_table": score(list(unique.values())),
    }, output.getvalue().encode()


def packet(table, tags, rad):
    totals = Counter()
    summaries = {}
    cert = {}
    largest = None
    first = None
    for group, keys in groups(tags):
        boxes = contexts(table, keys, rad)
        record = small(boxes) if len(boxes) <= 6 else details(boxes)
        cert[group] = record
        if "/" in group:
            summaries[group] = compact(record)
            continue
        counts, gain = gap_counts(record)
        counts["tables"] = 1
        counts["tables_with_tightening"] = int(counts["tightened"] > 0)
        counts["tables_with_new_strict"] = int(counts["additional_strict"] > 0)
        counts["tables_with_new_weak"] = int(counts["additional_weak_only"] > 0)
        for kind, d in record["recommendations"].items():
            counts[kind + "_unique_uniform_winner"] = int(bool(d["strict_winner"]))
            counts[kind + "_unique_min_upper"] = int(len(d["min_upper"]) == 1)
        totals.update(counts)
        if largest is None or gain > largest[0]:
            largest = gain, group
        if first is None and counts["additional_strict"]:
            first = group
    return {
        "sets": summaries,
        "probe_comparisons": dict(totals),
        "first_added_strict": first,
        "largest_tightening_fs_and_case": largest,
    }, cert


def outputs():
    require(sha(HERE / "plan.md") == trial.PLAN, "analysis plan")
    table, tags = data()
    summary = {}
    cert = {}
    for radius in RADII:
        summary[str(radius)], cert[str(radius)] = packet(table, tags, radius)
    methods, csv_body = transfer(table, tags)
    body = line(cert)
    require(len(body) < MAX, "certificate size")
    meta = {
        "schema": "sv-four-choice-1",
        "plan": trial.REGISTRATION,
        "plan_sha256": trial.PLAN,
        "probes_sha256": SOURCE,
        "evidence": "retrospective_conditional_asic_models",
        "observed_devices": 0,
        "fabrication_approval": False,
        "decision": "HOLD",
        "policies": [loss.label(i) for i in ALL],
        "results_by_radius_fs": summary,
        "transfer": methods,
        "choices_sha256": digest(csv_body),
        "certificates_plain_sha256": digest(body),
    }

    def pretty(doc):
        return (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode()

    return {
        "results.json": pretty(meta),
        "choices.csv": csv_body,
        "enrollment.json": pretty(sampling.design()),
        "certificates.json.z": body,
    }


def expand(blob):
    decoder = zlib.decompressobj()
    data = decoder.decompress(blob, MAX)
    require(
        decoder.eof and not decoder.unused_data and len(data) < MAX,
        "invalid certificate",
    )
    return data


def check(files):
    for k, v in files.items():
        data = (HERE / k).read_bytes()
        if k.endswith(".z"):
            data = expand(data)
        require(data == v, "different " + k)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--record", action="store_true", help="write initial outputs once"
    )
    parser.add_argument(
        "--raw", action="store_true", help="recheck the prior per-lane evidence first"
    )
    parser.add_argument(
        "--pair",
        nargs=4,
        metavar=("GROUP", "RADIUS", "LEFT", "RIGHT"),
        help="show an attaining realization, with policy indices from results.json",
    )
    args = parser.parse_args()
    if args.raw:
        raw.verify()
    files = outputs()
    if args.record:
        require(not any((HERE / k).exists() for k in files), "already recorded")
        for name, contents in files.items():
            with (HERE / name).open("xb") as f:
                f.write(zlib.compress(contents, 9) if name.endswith(".z") else contents)
    check(files)
    if args.pair:
        group, radius, left, right = args.pair
        i, j = int(left), int(right)
        table, tags = data()
        sets = dict(groups(tags))
        require(
            i in ALL
            and j in ALL
            and group in sets
            and radius in tuple(map(str, RADII)),
            "unknown group, radius or policy",
        )
        choices = loads(files["certificates.json.z"])[radius][group]
        delta, pivot = choices["max_delta_fs_and_pivot"][i][j]
        boxes = contexts(table, sets[group], int(radius))
        values = loss.witness(boxes, i, j, pivot)
        a, b = (loss.score(boxes, values, p) for p in (i, j))
        require(a - b == delta, "failed joint witness")
        print(
            dumps(
                {
                    "evidence": "model_only",
                    "group": group,
                    "pivot": pivot,
                    "delta_fs": delta,
                    "left": loss.label(i),
                    "right": loss.label(j),
                    "losses_fs": [a, b],
                    "contexts": [
                        [*k, arm, list(row)]
                        for k in sets[group]
                        for arm, row in enumerate(table[k])
                    ],
                    "witness_fs": values,
                }
            )
        )
    else:
        print(
            "818 conditional probes. Both layouts. 16 policies. No device measurements.",
            digest(files["results.json"]),
            "HOLD.",
        )


if __name__ == "__main__":
    main()
