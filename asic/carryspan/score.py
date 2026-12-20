"""Derive the smaller instrument verdict and keep the placement repair separate."""

import argparse
import csv
import json
from collections import Counter
from io import StringIO
from itertools import pairwise
from pathlib import Path

from asic.carryline import assess as original
from asic.offset.logic import MAP
from asic.recurrence import archives
from manufacturing.comparison import CORNERS
from manufacturing.records import formatted

from . import assay, delivery, stage, timing
from .stage import PROGRAMS, digest, require

SOURCE = "bf0896b14c8cebc9a5781bf6b03873d55615691b"
PREFIX = assay.PREFIX
RADIUS = 25_000
N = 1 << 32
FULL = N * N
PANELS = (1 << 104) - 1
RECORDS = delivery.RECORDS
JOBS = {
    "paths": (
        "feedback-carry-evaluate",
        "50595048927",
        "7bc2c22c8e7520ffab8157b6f99ae62302674f38",
    ),
    "logic": (
        "feedback-span-logic",
        "50595065073",
        "40d8751434561310c59549d75783ca1daef33236",
    ),
}


def reports(kind, record=False, fetch=False, raw=False, local=None):
    task, run, commit = JOBS[kind]
    root = RECORDS / kind
    names = (
        [m + "-logic.json" for m in delivery.RUNS]
        if kind == "logic"
        else [
            m + "-" + c + "-paths.json"
            for group in assay.LAYOUTS.values()
            for m in group
            for c in CORNERS
        ]
    )
    if record:
        receipt, data = archives.seal(run, commit, task)
        files = {k: json.loads(data[PREFIX + k]) for k in names}
    else:
        files, receipt = archives.read(task, names, prefix=PREFIX, root=root)
        if raw or fetch:
            archives.raw(receipt, task, fetch)
    manifest = archives.check(receipt, task)
    require(
        receipt["pin"]["run"] == run
        and receipt["pin"]["commit"] == commit
        and manifest["head_sha"] == SOURCE
        and set(manifest["files"]) == {PREFIX + k for k in names},
        "wrong observation run",
    )
    if local and kind == "paths":
        for k in names:
            require(
                (local / k).read_bytes() == formatted(files[k]),
                "different local result " + k,
            )
    if record:
        archives.retain(receipt, task, data, names, prefix=PREFIX, root=root)
    return files


def check_logic(records):
    for m in delivery.RUNS:
        doc = assay.document("span", m)
        item = records[m + "-logic.json"]
        net = item["mapped"]
        require(
            item["schema"] == "sv-carryspan-logic-1"
            and item["map"] == digest(MAP.encode())
            and item["mode"] == m
            and item["programs"] == delivery.LOCK
            and item["physical"] is item["approved"] is False
            and item["routed"] == doc["relation"]
            and item["gate_sha256"] == doc["net_sha256"]
            and item["area_um2"] > 0
            and net["registers"] == 206
            and net["outputs"] == 24
            and net["free"] == 225
            and net["mode"] == m
            and net["physical"] is net["approved"] is False
            and len(net["mutants"]) == len(item["routed"]["mutants"]) == 7
            and net["topology"]["tap_indices"] == list(stage.TAPS)
            and len(net["topology"]["ordered_cells"]) == 140,
            "unverified mapped or routed model",
        )
        source = digest(stage.rtl(m).encode())
        tests = [
            ("src/project.v", "alias", True, source),
            ("src/project.v", "cells", False, source),
            ("mapped.v", "mapped", False, net["net"]),
            ("routed.v", "routed", False, item["gate_sha256"]),
        ]
        require(
            item["tests"]
            == [
                {
                    "file": name,
                    "kind": k,
                    "functional_alias": alias,
                    "source": sha,
                    "result": stage.SIGNATURE,
                }
                for name, k, alias, sha in tests
            ],
            "incomplete simulations",
        )


def count(row):
    value = row["population"]
    require(
        type(value) is str and value.isdigit() and str(int(value)) == value,
        "count representation",
    )
    n = int(value)
    mask = int(row["panel"], 16)
    require(
        0 <= n <= FULL
        and len(row["panel"]) == 26
        and (n or mask == 0)
        and (n != FULL or mask == PANELS)
        and row["reference"] == (mask & (N - 1)).bit_count()
        and row["complement"] == ((mask >> 32) & ((1 << 36) - 1)).bit_count()
        and row["alternative"] == (mask >> 68).bit_count(),
        "sample count",
    )
    return n


def audit_rows(ctx, raw, doc, edge):
    width = len(doc["methods"]) * 32
    a, b = raw["arithmetic"][edge], raw["bypass"][edge]
    require(len(a) == len(b) == width + 16 and len(ctx["rows"]) == width, "path count")
    for i, line in enumerate(ctx["rows"]):
        aa, bb, paired = (line[k] for k in ("arithmetic", "bypass", "paired"))
        f, g, h = map(count, (aa, bb, paired))
        require(
            max(0, f + g - FULL) <= h <= min(f, g)
            and int(paired["panel"], 16) == int(aa["panel"], 16) & int(bb["panel"], 16)
            and f <= int(line["arithmetic_directions"]) <= FULL >> (i % 32 + 1)
            and g <= int(line["copy_directions"]) <= FULL,
            "non-nested support",
        )
        require(
            line["lane"] == i // 32
            and line["bit"] == i % 32
            and line["method"] == doc["methods"][i // 32]
            and line["arithmetic_fs"] == a[i]["period_fs"]
            and line["bypass_fs"] == b[i]["period_fs"]
            and line["paired_fs"] == line["arithmetic_fs"] - line["bypass_fs"]
            and line["residual_fs"] == a[i]["period_fs"] - a[i]["last_stage_fs"]
            and line["end"] == int(a[i]["end_direction"])
            and line["copy_end"] == int(b[i]["end_direction"]),
            "path join",
        )
        if i % 32 == 31:
            same = line["end"] == int(edge == "fall")
            require(
                line["xor"] == ("7fffffff" if same else "ffffffff")
                and line["covers_all_A"] is (f == N)
                and line["paired_all_A"] is (h == N)
                and (
                    not f or (aa["complement"] == 0 if same else aa["alternative"] == 0)
                ),
                "sign rule",
            )
    require(
        a[width:] == b[width:]
        and len(ctx["taps"]) == 16
        and [p["period_fs"] for p in ctx["taps"]] == [p["period_fs"] for p in a[width:]]
        and [p["stage"] for p in ctx["taps"]]
        == doc["registers"].get("tap_indices", list(range(110, 126))),
        "reference alignment",
    )


def capitalize(rows, field):
    return {k: max(row[field] for row in rows if row["method"] == k) for k in PROGRAMS}


def scan(doc, raw, record, edge, counts):
    r = record["signs"][edge]
    audit_rows(r, raw, doc, edge)
    rows = r["rows"]
    most = rows[31::32]
    widths = [p["period_fs"] for p in r["taps"]]
    costs = capitalize(rows, "arithmetic_fs")
    gaps = {k: min(v - widths[0], widths[-1] - v) for k, v in costs.items()}
    counts["traces"] += 1
    counts["taps_strict"] += int(all(x < y for x, y in pairwise(widths)))
    counts["within_range"] += sum(g > 2 * RADIUS for g in gaps.values())
    counts["above_last"] += sum(v > widths[-1] for v in costs.values())
    counts["maxima"] += len(gaps)
    for before, tap in pairwise(r["taps"]):
        require(before["period_fs"] + tap["step_fs"] == tap["period_fs"], "tap units")
        for correction in ("separate_ps", "shared_ps"):
            lo, hi = tap[correction]
            require(lo <= hi, "invalid delay bounds")
            counts[
                correction + ("_up" if lo > 0 else "_down" if hi < 0 else "_open")
            ] += 1
    counts["paths"] += len(rows)
    counts["universal_bypass"] += sum(count(x["bypass"]) == FULL for x in rows)
    counts["unsupported_arithmetic"] += sum(not count(x["arithmetic"]) for x in rows)
    counts["no_pair"] += sum(not count(x["paired"]) for x in rows)
    counts["bit31"] += len(most)
    counts["rule_all"] += sum(x["covers_all_A"] for x in most)
    counts["paired_all"] += sum(x["paired_all_A"] for x in most)
    counts["one_common"] += int(count(r["arithmetic_bit31"]) > 0)
    counts["one_common_paired"] += int(count(r["joint_bit31"]) > 0)
    counts["joint_maxima"] += int(count(r["joint_maxima"]) > 0)
    calls = None if not all(x["covers_all_A"] for x in most) else len(set(r["masks"]))
    counts[
        "no_full_cover"
        if calls is None
        else "one_broadcast"
        if calls == 1
        else "two_broadcasts"
    ] += 1
    original31 = original.compare_costs(capitalize(most, "arithmetic_fs"))
    corrected = original.compare_costs(capitalize(most, "paired_fs"), radius=2 * RADIUS)
    return {
        "first_fs": widths[0],
        "last_fs": widths[-1],
        "headroom_fs": gaps,
        "period_fs": costs,
        "masks": r["masks"],
        "coverage_calls": calls,
        "missing": [[x["lane"], x["method"]] for x in most if not x["covers_all_A"]],
        "joint_maxima": r["joint_maxima"],
        "paired_bit31": corrected,
        "raw_bit31": original31,
        "paired_reversals": original.reversals(original31, corrected),
    }


def analyze(group, records, export):
    observed = {}
    totals = Counter()
    docs, pin = assay.receipt(group)
    for m in assay.LAYOUTS[group]:
        doc = assay.document(group, m)
        observed[m] = {}
        for c in CORNERS:
            stem = m + "-" + c
            r = records[stem + "-paths.json"]
            base = docs[stem + ".rpt"]
            require(
                r["schema"] == "sv-carry-observation-1"
                and r["group"] == group
                and r["physical"] is r["approved"] is False
                and r["mode"] == m
                and r["corner"] == c
                and r["summary_sha256"] == digest(formatted(base))
                and r["net_sha256"] == doc["net_sha256"]
                and r["sdf_sha256"] == doc["sdf_sha256"][c]
                and r["model"] == pin["pin"]["commit"]
                and r["state"] == base["unrestricted"]
                and not r["state"]["fanout_violations"],
                "inconsistent observation",
            )
            signs = {e: scan(doc, base, r, e, totals) for e in timing.DIRECTIONS}
            both = []
            for e in timing.DIRECTIONS:
                for x in r["signs"][e]["rows"]:
                    both.append(x)
                    export.append(
                        {
                            "pair": group,
                            "layout": m,
                            "corner": c,
                            "launch": e,
                            **{
                                k: x[k]
                                for k in (
                                    "method",
                                    "lane",
                                    "bit",
                                    "arithmetic_fs",
                                    "bypass_fs",
                                    "paired_fs",
                                    "residual_fs",
                                    "end",
                                    "copy_end",
                                )
                            },
                            **{
                                k: x[k]["population"]
                                for k in ("arithmetic", "bypass", "paired")
                            },
                            "xor": x.get("xor", ""),
                            "equal_input_mask": "0x" + x["paired"]["panel"],
                        }
                    )
            full = original.compare_costs(capitalize(both, "arithmetic_fs"))
            best = min(full["cost_fs"].values())
            full["ratio"] = {k: v / best for k, v in full["cost_fs"].items()}
            full["regret"] = {k: (v - best) / best for k, v in full["cost_fs"].items()}
            residual = original.compare_costs(capitalize(both, "residual_fs"))
            worst = max(full["cost_fs"].values())
            headroom = worst - base["unrestricted"]["control_fs"]
            observed[m][c] = {
                "full": full,
                "residual": residual,
                "signs": signs,
                "control_margin_fs": headroom,
                "band": 20_000_000 <= worst <= 100_000_000 and headroom > 0,
            }
    left, right = observed.values()
    flips = {c: original.reversals(left[c]["full"], right[c]["full"]) for c in CORNERS}
    require(
        totals["traces"] == 12
        and totals["maxima"] == 48
        and totals["paths"] == (1536 if group == "span" else 3072)
        and totals["bit31"] * 32 == totals["paths"],
        "wrong denominator",
    )
    return {
        "observations": observed,
        "counts": dict(totals),
        "reversals": flips,
        "tests": {
            "bypass": totals["universal_bypass"] == totals["paths"],
            "all_top_inputs": totals["rule_all"] == totals["bit31"],
            "strict_taps": totals["taps_strict"] == 12,
            "brackets": totals["within_range"] == 48,
            "skip8_typical": all(
                "skip8" in item["tt"]["full"]["winners"] for item in (left, right)
            ),
            "neural_above_skip8": all(
                v["full"]["cost_fs"]["neural"] > v["full"]["cost_fs"]["skip8"]
                for item in (left, right)
                for v in item.values()
            ),
            "window": all(v["band"] for item in (left, right) for v in item.values()),
        },
    }


def run(record=False, fetch=False, raw=False, local=None):
    require(
        stage.manifest() == stage.LOCK.read_bytes()
        and digest(stage.LOCK.read_bytes()) == delivery.LOCK,
        "changing experiment",
    )
    check_logic(reports("logic", record, fetch, raw))
    data = reports("paths", record, fetch, raw, local)
    export = []
    groups = {group: analyze(group, data, export) for group in assay.LAYOUTS}
    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(export[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(export)
    body = stream.getvalue().encode()
    require(len(export) == 4608, "incomplete pairs")
    doc = {
        "schema": "sv-carryspan-score-1",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "plan": stage.PLAN,
        "timing": assay.SOURCE,
        "evidence": SOURCE,
        "radius_fs": RADIUS,
        "table_sha256": digest(body),
        "groups": groups,
    }
    for name, content in (("comparison.json", formatted(doc)), ("cases.csv", body)):
        target = RECORDS / name
        if record:
            with target.open("xb") as f:
                f.write(content)
        require(target.read_bytes() == content, "incorrect reduction")
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    p = cli.add_mutually_exclusive_group()
    p.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--raw", action="store_true")
    cli.add_argument("--local", type=Path)
    result = run(**vars(cli.parse_args()))
    for name, item in result["groups"].items():
        print(name, item["counts"])
        print(name, item["tests"])
        print("Reversals", item["reversals"])
    print("Rechecked 4,608 pairs", result["table_sha256"], "HOLD")
