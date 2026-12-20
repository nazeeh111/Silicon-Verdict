"""Score the frozen transfer experiment. It does not select new inputs."""

import argparse
import csv
import io
import json
from collections import Counter
from functools import lru_cache
from math import comb

from .. import diagnosis
from ..check import MODES, formatted, need, sha
from . import archive as records
from . import simulate as s

ROOT = s.HERE / "transfer"
PROBE = 6
IDENTIFY = (19, 30, 47)
ALL = (1 << 65536) - 1
SOURCE = "2920e7272df0e5ac2d62c6a75591496fd3575de62a9eaf8b46fb8a1c24fc6ad9"


def check_plan():
    path = s.HERE.parent / "inversions/selection.json"
    data = path.read_bytes()
    source = json.loads(data)["objectives"]
    need(
        s.digest(s.HERE / "plan.md") == s.PLAN
        and sha(data) == SOURCE
        and source["detect"]["inputs"] == [PROBE]
        and source["diagnose"]["inputs"] == list(IDENTIFY),
        "frozen probes",
    )


def distinct(row, cols, ix):
    return tuple(bytes(cols[j][i] for j in row) for i in ix)


def score(mode, cols, rows):
    check_plan()
    records.serial_order(cols, rows)
    need(len(set(cols)) == len(cols), "column alias")
    cases = [tuple(v[2:10]) for v in rows]
    healthy = cases[0]
    gold = bytes((21 * a + 25 * q) & 255 for q in range(256) for a in range(256))
    operand = bytes(range(256)) * 256
    inverted = bytes(reversed(range(256))) * 256
    need(
        all(cols[x] == gold for x in healthy)
        and cols[rows[0][-2]] == operand
        and cols[rows[0][-1]] == inverted,
        "fault-free control",
    )

    @lru_cache(None)
    def diff(a, b):
        if a == b:
            return 0
        return diagnosis.different(cols[a], cols[b])

    def separates(a, b):
        mask = 0
        for left, right in zip(a, b, strict=True):
            if left != right:
                mask |= diff(min(left, right), max(left, right))
            if mask == ALL:
                break
        return mask

    def witness(k, i, other=None):
        q, a = divmod(i, 256)
        record = {
            "sites": rows[k][:2],
            "input": i,
            "a": a,
            "q": q,
            "correct": gold[i],
            "observed": [cols[x][i] for x in rows[k][2:]],
        }
        if other is not None:
            record.update(
                {
                    "compared_to": rows[other][:2],
                    "other": [cols[x][i] for x in rows[other][2:]],
                }
            )
        return record

    controls = cases[:42]
    need(
        len(set(controls)) == {"four": 33, "exchange4": 31}[mode],
        "different single classes",
    )
    refs = {}
    for i, r in enumerate(controls):
        key = distinct(r, cols, IDENTIFY)
        refs.setdefault(key, i)
        need(cases[refs[key]] == r, "prior test does not diagnose singles")
        need(
            bool(separates(r, healthy) & (1 << PROBE)) == (r != healthy),
            "prior test does not detect singles",
        )

    classes = {}
    changed = [separates(r, healthy) for r in cases]
    rows_out = []
    first = {}
    total = Counter()
    pair_count = Counter(alias_none=0, alias_single=0, alias_healthy=0)
    class_count = Counter(healthy=0, single=0, new=0)
    for k, r in enumerate(cases):
        if k == 42:
            continue
        classes.setdefault(r, k)
        if k < 43:
            continue
        left, right = rows[k][:2]
        kind = "healthy" if r == healthy else ("single" if r in controls else "new")
        class_count[kind] += 1
        seen = bool(changed[k] & (1 << PROBE))
        missed = not seen and r != healthy
        if missed and "missed" not in first:
            first["missed"] = witness(k, diagnosis.first(changed[k]), 0)
            first["at_probe"] = witness(k, PROBE, 0)
        singles = refs.get(distinct(r, cols, IDENTIFY))
        alias = "none"
        if kind == "new" and singles is not None:
            alias = "single" if singles else "healthy"
            if "alias_" + alias not in first:
                first["alias_" + alias] = witness(
                    k, diagnosis.first(separates(r, controls[singles])), singles
                )
        same = ALL ^ separates(r, (r[0],) * 8)
        unanimous = same & changed[k]
        echo_d = diff(rows[k][-2], rows[0][-2])
        echo_i = diff(rows[k][-1], rows[0][-1])
        cancel = changed[left] & changed[right] & (ALL ^ changed[k])
        counts = {
            "wrong": changed[k],
            "unanimous": unanimous,
            "direct_miss": unanimous & ~echo_d,
            "both_miss": unanimous & ~(echo_d | echo_i),
            "cancel": cancel,
        }
        stats = {name: mask.bit_count() for name, mask in counts.items()}
        total.update(stats)
        for name, mask in counts.items():
            pair_count[name] += int(bool(mask))
            if mask and name not in first:
                i = diagnosis.first(mask)
                first[name] = witness(k, i)
                if name == "cancel":
                    first[name]["constituents"] = [
                        witness(n, i)["observed"] for n in (left, right)
                    ]
        pair_count["missed"] += int(missed)
        pair_count["alias_" + alias] += 1
        rows_out.append(
            {
                "left": left,
                "right": right,
                "case": k,
                "response": classes[r],
                "kind": kind,
                "detected": int(seen),
                "alias": alias,
                "alias_case": singles if alias != "none" else "",
                **stats,
            }
        )

    signatures = Counter(distinct(r, cols, IDENTIFY) for r in classes)
    unresolved = sum(comb(v, 2) for v in signatures.values())
    need(
        sum(class_count.values()) == len(rows_out) == 820
        and 820 - pair_count["wrong"] == class_count["healthy"]
        and pair_count["alias_none"]
        + pair_count["alias_healthy"]
        + pair_count["alias_single"]
        == 820,
        "pair count",
    )
    aliases = Counter(
        row["alias"] for row in rows_out if row["case"] == row["response"]
    )
    info = {
        "mode": mode,
        "plan": s.REVISION,
        "selection_sha256": SOURCE,
        "detection_input": PROBE,
        "diagnosis_inputs": list(IDENTIFY),
        "input_pairs_per_case": 65536,
        "pair_cases": 820,
        "pair_input_cases": 820 * 65536,
        "pairs_by_equivalence": dict(class_count),
        "pairs": dict(pair_count),
        "exposures": dict(total),
        "witnesses": first,
        "arithmetic_classes": {
            "full": len(classes),
            "new": len(classes) - len(set(controls)),
            "new_missed": sum(
                1
                for r, k in classes.items()
                if k > 42 and not changed[k] & (1 << PROBE)
            ),
            "new_alias_to_healthy": aliases["healthy"],
            "new_alias_to_single": aliases["single"],
            "distinguished_signatures": len(signatures),
            "distinct_pairs": comb(len(classes), 2),
            "unresolved_pairs": unresolved,
        },
        "physical": False,
        "decision": "HOLD",
        "approved": False,
    }
    io_buf = io.StringIO(newline="")
    output = csv.DictWriter(io_buf, fieldnames=rows_out[0], lineterminator="\n")
    output.writeheader()
    output.writerows(rows_out)
    return info, io_buf.getvalue().encode("ascii")


def replay():
    artifacts = {}
    results = {}
    for mode in MODES:
        cols, rows, record, mutation = records.inputs(mode)
        need(records.verify(mode, cols, rows, record) == mutation, "incomplete capture")
        results[mode], measurements = score(mode, cols, rows)
        results[mode].update(
            {"samples": record["outputs"]["samples.bin"], "table": sha(measurements)}
        )
        artifacts[mode + ".csv"] = measurements
    verdicts = {
        "miss_in_both": all(v["pairs"]["missed"] > 0 for v in results.values()),
        "alias_to_single_in_both": all(
            v["pairs"]["alias_single"] > 0 for v in results.values()
        ),
        "all_unanimous_caught": all(
            v["exposures"]["both_miss"] == 0 for v in results.values()
        ),
    }
    artifacts["outcomes.json"] = formatted(
        {
            "results": results,
            "predictions_supported": verdicts,
            "decision": "HOLD",
            "physical": False,
            "approved": False,
        }
    )
    return artifacts


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    reports = replay()
    if args.record:
        ROOT.mkdir(exist_ok=False)
        for name, buf in reports.items():
            (ROOT / name).write_bytes(buf)
    need(
        {f.name: f.read_bytes() for f in ROOT.iterdir()} == reports,
        "different transfer result",
    )
    report = json.loads(reports["outcomes.json"])
    for mode, row in report["results"].items():
        print(
            mode,
            row["pairs_by_equivalence"],
            row["pairs"],
            row["exposures"],
            row["arithmetic_classes"],
        )
    print(report["predictions_supported"], "simulation only. HOLD")
