"""Recompute the two-layout min-max decision, optionally down to individual pin reports.

The compact check uses only the main checkout. --raw reads pinned evidence
commits, --fetch first restores them. No STA executable or PDK is used.
"""

import argparse
import csv
import io
import json
import re
from collections import Counter
from decimal import Decimal
from itertools import product

from manufacturing.records import REPOSITORY, tree

from .independent import ARMS, HERE, IMAGES, expect, sha, verify

RUN = "49011936582"
SOURCE = "16a355e3b2a039c8da3683122e701f63ee60abe6"
EVIDENCE = "852090c78f1fe4db4edf5a69bf1f6a8de4931d84"
MANIFEST = "263ea0e7ec14b274fb435fd971dd17458bce2aa13bd1ab51782b8c9510d61c24"
PLAN = "b7fd88afcb0259476a9e60814da6be3aa0d26e9f6f32caaae119af7d64e9406f"
PREVIOUS = "911b4cc855087721429ee38555210177110dd1c7aef64cec2c9fbc666151efc4"
TOGGLE = HERE.parent / "toggle"
CORNERS = ("ff", "tt", "ss")
DIRECTIONS = ("direct", "challenger")
THRESHOLD = 50_000
BASE = ["arm", "bit", "word", "words", "sha256", "exact"]
FIELDS = [
    f"{layout}_{model}{term}"
    for layout, model, term in product(IMAGES, ("", "sdf_"), (*DIRECTIONS, "control"))
]


def parse(body):
    reader = csv.DictReader(io.StringIO(body.decode("ascii")))
    expect(reader.fieldnames == BASE + FIELDS, "score columns")
    rows = []
    known = set()
    for item in reader:
        expect(None not in item and None not in item.values(), "row shape")
        expect(item["exact"] in ("True", "False"), "lost status")
        item["exact"] = item["exact"] == "True"
        expect(re.fullmatch("[0-9a-f]{64}", item["sha256"]), "mask digest")
        for field in ("bit", "word", "words", *FIELDS):
            if not item["exact"] and field in FIELDS:
                expect(item[field] == "", "scores for unresolved trial")
                item[field] = None
            else:
                item[field] = int(item[field])
        key = (item["arm"], item["bit"], item["word"])
        expect(
            key not in known
            and item["arm"] in ARMS
            and 0 <= item["bit"] <= 7
            and 0 <= item["word"] < 65536
            and 0 < item["words"] <= 65536 - item["word"],
            "duplicate or impossible stimulus",
        )
        known.add(key)
        if item["exact"]:
            for m, method in product(IMAGES, ("", "sdf_")):
                expect(
                    sum(item[f"{m}_{method}{d}"] for d in DIRECTIONS) <= 0,
                    "contradictory orders",
                )
        rows.append(item)
    return rows


def best(rows, method):
    """Scan both directions. Count each (bit,word) only once at each threshold."""
    result = {"exact_words": 0, "positive_words": 0, "clears_words": 0}
    options = []
    for row in rows:
        if not row["exact"]:
            continue
        scores = []
        for index, direction in enumerate(DIRECTIONS):
            terms = {}
            middle = "sdf_" if method == "sdf" else ""
            for m in IMAGES:
                terms[m + "_pair"] = row[m + "_" + middle + direction]
                if method != "without_controls":
                    terms[m + "_control"] = row[m + "_" + middle + "control"]
            minimum = min(terms.values())
            scores.append(minimum)
            weight = (minimum, -index, -row["bit"], -row["word"])
            options.append((weight, direction, row, terms))
        result["exact_words"] += row["words"]
        if any(s > 0 for s in scores):
            result["positive_words"] += row["words"]
        if any(s > THRESHOLD for s in scores):
            result["clears_words"] += row["words"]
    if not options:
        return dict(result, best=None)
    weight, who, r, terms = max(options, key=lambda t: t[0])
    b, a = divmod(r["word"], 256)
    return dict(
        result,
        best={
            "target": r["bit"],
            "word": r["word"],
            "input_bytes": [a, b, a ^ 1, b],
            "direction": who,
            "margin_fs": weight[0],
            "terms_fs": terms,
            "limiting": [k for k in terms if terms[k] == weight[0]],
            "clears_25ps": weight[0] > THRESHOLD,
            "mask_sha256": r["sha256"],
        },
    )


def prior(arm, rows):
    data = (TOGGLE / "contrasts.csv").read_bytes()
    expect(sha(data) == PREVIOUS, "different original trial")
    area, delay = [
        r for r in csv.DictReader(io.StringIO(data.decode())) if r["contrast"] == arm
    ]
    who = area["predicted_faster"]
    address = int(area["a0"]) + 256 * int(area["b0"])
    found = [
        r for r in rows if r["bit"] == int(area["output_bit"]) and r["word"] == address
    ]
    expect(len(found) == int(delay["exact"]), "historical witness")
    if not found:
        return None
    (selected,) = found
    for old in (area, delay):
        m = old["implementation"]
        expect(
            old["predicted_faster"] == who
            and selected[m + "_" + who] == int(old["pair_min_fs"])
            and selected[m + "_control"] == int(old["control_min_fs"]),
            "changed historical score",
        )
    return min(int(d["score_fs"]) for d in (area, delay))


def tradeoff(rows):
    """Post-analysis sensitivity. Move only the control ceilings and hold routed paths fixed."""
    expect(rows and all(r["exact"] for r in rows), "uncertain control frontier")
    passing = []
    for row in rows:
        pair = max(min(row[m + "_" + d] for m in IMAGES) for d in DIRECTIONS)
        if pair > THRESHOLD:
            passing.append(row)
    best_control = max(
        (min(r[m + "_control"] for m in IMAGES) for r in passing), default=None
    )
    return {
        "pair_classes": len(passing),
        "pair_tuples": sum(r["words"] for r in passing),
        "maximum_control_fs_given_pair": best_control,
        "first_uniform_reduction_fs": None
        if best_control is None
        else max(0, THRESHOLD - best_control + 1),
    }


def fs(number):
    value = Decimal(str(number)) * 1000
    expect(value.is_finite() and int(value) == value, "invalid picoseconds")
    return int(value)


def controls(mode):
    record = json.loads((TOGGLE / mode / "implementation.json").read_bytes())
    out = {}
    for corner in CORNERS:
        r = record["timing"][corner]["select"]
        x = r["paths_ps"]
        values = [
            fs(v["max"])
            for k, v in x.items()
            if k not in {f"capture_{i:02}" for i in range(2, 14)}
        ]
        out[corner] = max(values)
        expect(out[corner] == fs(r["control_ps"]), "incorrect control ceiling")
    expect(
        record["physical"] is False and record["tree"] == IMAGES[mode],
        "layout identity",
    )
    return out, record


def check_scores(summary, rows):
    expect(
        summary["schema"] == "sv-common-choice-v1"
        and summary["evidence"] == "post_transfer_asic_models"
        and summary["physical"]
        is summary["prospective"]
        is summary["authorization"]
        is False
        and summary["unchanged_transfer_successes"] == 0
        and summary["threshold_fs"] == THRESHOLD
        and summary["plan_sha256"] == PLAN,
        "scope, threshold or original outcome",
    )
    expect(
        summary["results"].keys() == summary["population"].keys() == ARMS.keys()
        and summary["gates"].keys() == summary["layouts"].keys() == IMAGES.keys(),
        "incomplete experiment",
    )
    for arm in ARMS:
        subset = [r for r in rows if r["arm"] == arm]
        counts = summary["population"][arm]
        expect(
            counts["changed"] == (130560 if arm.startswith("add") else 195072)
            and counts["joint"] == sum(r["words"] for r in subset)
            and len(subset) == counts["classes"] >= counts["before_refinement"] > 0
            and all(counts["joint"] <= counts[k] <= counts["changed"] for k in IMAGES)
            and counts["area"] + counts["delay"] - counts["joint"] <= counts["changed"],
            "population mismatch",
        )
        metric = {
            k: best(subset, k) for k in ("joint_score", "without_controls", "sdf")
        }
        missing = counts["joint"] - metric["joint_score"]["exact_words"]
        metric.update(
            unresolved=missing, frozen_score_fs_if_available=prior(arm, subset)
        )
        expect(metric == summary["results"][arm], "choice differs for " + arm)
        expect(not missing, "unresolved timing, no exhaustive claim")
    for mode in IMAGES:
        ctrl, ref = controls(mode)
        receipt = summary["layouts"][mode]
        gates = summary["gates"][mode]
        expect(
            receipt["control_fs"] == ctrl
            and receipt["netlist"] == ref["netlist"]
            and receipt["gds_sha256"] == ref["gds_sha256"]
            and receipt["outcomes"] == {"exact": receipt["requests"]},
            "incomplete timing record",
        )
        expect(
            gates["netlist_sha256"] == ref["netlist"]
            and gates["physical"] is False
            and gates["false_pin_rejected"] is True
            and gates["trials"] == 2 * len(ARMS)
            and gates["byte_checks"] == gates["trials"] * 38
            and gates["pin_checks"] > 0,
            "missing positive or negative gate replay",
        )


def pin_lead(report, desc):
    (path,) = json.loads(report, parse_float=Decimal)["checks"]
    chain = []
    for _, edge, start, end in desc["path"]:
        chain.extend([(start, "v" if edge else "^"), (end, "v" if edge else "^")])
    expect(
        path["type"] == "check"
        and path["path_type"] == "max"
        and path["startpoint"] == chain[0][0] == "ui_in[0]"
        and path["endpoint"] == chain[-1][0] == desc["capture_d"]
        and [(e["pin"], e["sv_transition"]) for e in path["source_path"]] == chain,
        "directed path mismatch",
    )
    # The constrained transfer is 20 ns minus the 4 ns external delay.
    value = Decimal(16_000_000) - Decimal(path["slack"]) * 10**15
    expect(value.is_finite() and -5_000_000 < value < 20_000_000, "out of range")
    return round(value)


def compare_reports(mode, receipt, pins, files):
    from characterization.toggle.run import prepare_query

    reports = {}
    for name, digest in receipt["reports"].items():
        raw = files["audit/" + name]
        expect(sha(raw) == digest, "pin reports changed")
        chunk = json.loads(raw)
        expect(chunk and not chunk.keys() & reports.keys(), "empty or duplicate report")
        reports.update(chunk)
    data = files["audit/" + mode + "-measurements.json"]
    expect(sha(data) == receipt["measurements_sha256"], "lead table changed")
    measured = json.loads(data)
    old = json.loads((TOGGLE / mode / "paths.json").read_bytes())
    current = set()
    timing = {}
    for key, desc in pins.items():
        timing[key] = {}
        for c in CORNERS:
            tag = sha(prepare_query(desc, c).encode())
            body = reports[tag]
            value = pin_lead(body, desc)
            expect(
                measured[tag]
                == {
                    "required_fs": value,
                    "status": "exact",
                    "report_sha256": sha(body.encode()),
                },
                "raw timing mismatch",
            )
            if tag in old:
                expect(measured[tag] == old[tag], "historical query mismatch")
            timing[key][c] = value
            current.add(tag)
    expect(
        current == measured.keys() == reports.keys()
        and len(current) == receipt["requests"]
        and len(current - old.keys()) == receipt["new"],
        "unaccounted timing",
    )
    return timing


def reduce_terms(mode, keys, pins, timing, ctrl):
    """Rebuild six terms from closed femtosecond intervals, independently of the search."""
    result = {}
    for method in ("", "sdf_"):
        margin = {"direct": [], "challenger": [], "control": []}
        for c in CORNERS:
            lanes = []
            for k in keys:
                v = timing[k][c]
                lo, hi = map(fs, pins[k]["timing"][c]["lead_ps"]) if method else (v, v)
                expect(lo <= hi, "inverted interval")
                lanes.append((lo, hi))
                margin["control"].append(lo - ctrl[c])
            for direct, other in zip(lanes[:2], lanes[2:], strict=True):
                margin["direct"].append(other[0] - direct[1])
                margin["challenger"].append(direct[0] - other[1])
        for field, entries in margin.items():
            result[mode + "_" + method + field] = min(entries)
    return result


def detailed(summary, rows, files, fetch, gates=False):
    from characterization.paired.replay import tests

    group_bytes = files["audit/classes.json"]
    expect(sha(group_bytes) == summary["classes_sha256"], "class record changed")
    groups = json.loads(group_bytes)
    pins = {}
    prefix = {}
    for m in IMAGES:
        if fetch:
            tree(IMAGES[m], True)
        blob = files[f"audit/{m}-paths.json"]
        spec = summary["layouts"][m]
        expect(sha(blob) == spec["paths_sha256"], "path specifications changed")
        pins[m] = json.loads(blob)
        prefix[m] = compare_reports(m, spec, pins[m], files)
    verify(groups, pins)
    counts = {k: Counter() for k in ARMS}
    all_rows = {(r["arm"], r["bit"], r["word"]): r for r in rows}
    selection = {m: {} for m in IMAGES}
    for g in groups:
        arm, bit = g["arm"], g["bit"]
        for kind in ("changed", "area", "delay", "joint", "before_refinement"):
            counts[arm][kind] += g[kind]
        counts[arm]["classes"] += len(g["classes"])
        opt = summary["results"][arm]["joint_score"]["best"]
        for item in g["classes"]:
            row = all_rows.pop((arm, bit, item["word"]))
            expect(
                item["words"] == row["words"] and item["sha256"] == row["sha256"],
                "mask or weight mismatch",
            )
            for m in IMAGES:
                values = reduce_terms(
                    m, item[m], pins[m], prefix[m], summary["layouts"][m]["control_fs"]
                )
                expect(
                    all(row[k] == v for k, v in values.items()), "incorrect class score"
                )
                if (bit, item["word"]) == (opt["target"], opt["word"]):
                    selection[m][arm] = {
                        "selected": {
                            "target": bit,
                            "stimulus": opt["input_bytes"],
                            "changing_input": 0,
                            "paths": [pins[m][k] for k in item[m]],
                        }
                    }
    expect(not all_rows and summary["population"] == counts, "incorrect summary")
    for m in IMAGES:
        layout = {"comparisons": {k: selection[m][k] for k in ARMS}}
        body, metrics = tests("lead", layout)
        receipt = summary["gates"][m]
        expect(
            sha(body.encode()) == receipt["test_sha256"]
            and all(receipt[k] == v for k, v in metrics.items()),
            "bench differs",
        )
        if gates:
            from characterization.library import verify as check_library
            from characterization.paired.replay import simulate

            from .independent import read_net

            check_library()
            actual = simulate(
                "lead",
                layout,
                read_net(m).encode(),
                HERE.parents[1] / "build/crossmap/recheck" / m,
            )
            expect(actual == receipt, "gate replay differs")


def audit(raw=False, fetch=False, gates=False):
    expect(sha((HERE / "plan.md").read_bytes()) == PLAN, "protocol changed")
    meta = (HERE / "manifest.json").read_bytes()
    expect(sha(meta) == MANIFEST, "source manifest")
    manifest = json.loads(meta)
    expect(
        manifest["head_sha"] == SOURCE
        and manifest["conclusion"] == "success"
        and manifest["path"] == ".github/workflows/crossmap.yml"
        and manifest["html_url"] == REPOSITORY + "/actions/runs/" + RUN,
        "source run",
    )
    for name in ("scores.csv", "summary.json"):
        expect(
            sha((HERE / name).read_bytes()) == manifest["files"]["audit/" + name],
            "changed " + name,
        )
    summary = json.loads((HERE / "summary.json").read_bytes())
    data = (HERE / "scores.csv").read_bytes()
    expect(sha(data) == summary["scores_sha256"], "score digest")
    rows = parse(data)
    check_scores(summary, rows)
    if raw or fetch or gates:
        files = tree(EVIDENCE, fetch)
        expect(
            files["manifest.json"] == meta
            and {
                k: sha(v)
                for k, v in files.items()
                if k not in ("README.md", "manifest.json")
            }
            == manifest["files"],
            "raw inventory",
        )
        detailed(summary, rows, files, fetch, gates)
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--raw",
        action="store_true",
        help="also check raw archived timing and both gate graphs",
    )
    p.add_argument(
        "--fetch", action="store_true", help="fetch evidence and run the full audit"
    )
    p.add_argument(
        "--gates",
        action="store_true",
        help="also resimulate the derived benches with Icarus and the pinned IHP library",
    )
    s = audit(**vars(p.parse_args()))
    print(
        "PASS post-transfer model check. Original transfer stays at 0/4. No hardware tested."
    )
    for arm, item in s["results"].items():
        opt = item["joint_score"]["best"]
        print(
            arm,
            opt["margin_fs"],
            "fs",
            opt["direction"],
            "limited by",
            *opt["limiting"],
        )
    print(
        "Diagnostic only. Shift both control ceilings with all other leads held fixed."
    )
    table = parse((HERE / "scores.csv").read_bytes())
    for arm in ARMS:
        print(arm, tradeoff([r for r in table if r["arm"] == arm]))
