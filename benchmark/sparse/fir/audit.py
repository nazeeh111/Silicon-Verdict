"""Read both finished cohorts without importing either policy or scorer.

Uses the archived endpoint slacks, chosen job IDs and attained perturbations.
Intentionally rejects an incomplete replacement dataset. This checks the
published finite populations, not the correctness of the EDA tools.
"""

import csv
import hashlib
import io
import json
import zlib
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations
from math import ceil
from pathlib import Path

from .certificate import PARTS, RADII, check, confirm_pair, confirm_root, losses

HERE = Path(__file__).resolve().parent
SETS = {
    "accumulate": (
        "abc",
        24,
        190,
        42,
        "9dc5118841f5abc2917656d632d7233735c1aee954a96ae32168287961d29f34",
    ),
    "fir": (
        "abcdefgh",
        64,
        640,
        34,
        "1ae9f89119cb75fe74d57514ba963819444fc02c6850d07072d33f332314caa4",
    ),
}
COLUMNS = tuple(f"{c}_{s}_fs" for c in ("tt", "ss", "ff") for s in ("left", "right"))
CONTROLS = ["direct", "balanced", "folded", "digits", "csa", "majority"]


def read(path):
    raw = path.read_bytes()
    return zlib.decompress(raw) if path.suffix == ".z" else raw


def table(path, *keys):
    result = {}
    for row in csv.DictReader(io.StringIO(read(path).decode("ascii"))):
        k = tuple(row[key] for key in keys)
        check(k not in result, "duplicate row")
        result[k] = row
    return result


def reports(base, batches):
    out = {}
    for batch in batches:
        record = json.loads(read(base / (batch + ".json.z")))
        data = record["results"]
        check(
            data
            and not out.keys() & data.keys()
            and record["phase"] == batch
            and record["approved"] is record["physical"] is False,
            "replacement batch",
        )
        out.update(data)
    return out


def clock(view):
    check(len(view["hold"]) == len(view["setup"]) == 10, "missing endpoint")
    slack = min(x[0] for x in view["hold"])
    worst = max(20_000_000 - x[0] for x in view["setup"])
    check(
        0 <= slack == view["hold_fs"]
        and 0 < worst == view["period_fs"]
        and view["missing_checks"] is False
        and type(view["limit_violations"]) is int
        and view["limit_violations"] >= 0,
        "setup, hold or electrical failure",
    )
    return worst


def timing(data, mapped, row, sinks):
    check(
        data["issues"] == []
        and row["issues"] == ""
        and row["status"] == "complete"
        and data["map"] == mapped["map"] == row["map"]
        and data["source"] == mapped["source"]
        and int(row["ticks"]) == mapped["logic"]["ticks"]
        and int(row["mapped_fs"]) == clock(mapped["ideal"]),
        "failed or mismatched source",
    )
    values = []
    for col in COLUMNS:
        c, s, _ = col.split("_")
        block = data["sides"][s]
        view = block["views"][c]
        check(
            not block["issues"]
            and block["proof"] is True
            and block["antenna"] == block["drc"] == 0
            and not block["connectivity"]["disconnected"]
            and not block["connectivity"]["different_pins"]
            and not block["connectivity"]["sta_exceptions"]
            and block["clock"]["sinks"]
            == sinks
            == sum(block["clock"]["clock_depth"].values())
            and not block["clock"]["violations"][c]
            and view["signal_annotation"] is True
            and view["limit_violations"] == 0,
            "invalid layout",
        )
        if sinks == 34:
            proof = block["domain"]
            check(
                proof["words"] == 2**24
                and proof["edges"] == 2
                and proof["truth"]
                == mapped["domain"]["rtl"]["truth"]
                == mapped["domain"]["mapped"]["truth"],
                "incomplete filter validation",
            )
        t = clock(view)
        check(t == int(row[col]), "timing table differs from slack")
        values.append(t)
    return values


def policy(rows, key):
    data = [int(t[key + "_fs"]) for t in rows]
    excess = [int(t[key + "_excess_fs"]) for t in rows]
    return {
        "complete": len(data),
        "sum_fs": sum(data),
        "worst_fs": max(data),
        "sum_excess_fs": sum(excess),
        "worst_excess_fs": max(excess),
        "minimax_choices": excess.count(0),
        "wins_everywhere": data.count(0),
        "over_50ps": sum(v > 50_000 for v in data),
    }


def summarize(rows):
    diff = [int(row["mapped_minus_fitted_fs"]) for row in rows]
    return {
        "tasks": len(diff),
        "total_fs": sum(diff),
        "changed": sum(row["mapped"] != row["fitted"] for row in rows),
        "improved": sum(v > 0 for v in diff),
        "equal": diff.count(0),
        "worse": sum(v < 0 for v in diff),
        "min_change_fs": min(diff),
        "max_change_fs": max(diff),
    }


def decisions(row, task, costs, maps):
    best = min(costs.values())
    winners = sorted(k for k, v in costs.items() if v == best)
    a, b = row["mapped"], row["fitted"]
    check(
        row["status"] == "complete"
        and row["failed_jobs"] == ""
        and int(row["maps"]) == len(set(maps.values()))
        and int(row["sources"]) == len(costs)
        and int(row["oracle_fs"]) == best
        and row["optimal_jobs"].split() == winners
        and int(row["common_winner"]) == (best == 0)
        and int(row["changed"]) == (a != b)
        and int(row["mapped_minus_fitted_fs"]) == costs[a] - costs[b],
        "cost or exclusion mismatch",
    )
    chosen = {k: v["chosen"] for k, v in task["votes"].items()}
    if "conventional_oracle" in row:
        check(int(row["changed_map"]) == (maps[a] != maps[b]), "map change")
        chosen["conventional_oracle"] = min(
            (task["aliases"][j] for j in CONTROLS), key=costs.get
        )
    for name, j in chosen.items():
        check(
            row[name] == j
            and int(row[name + "_fs"]) == costs[j]
            and int(row[name + "_excess_fs"]) == costs[j] - best,
            "decision differs",
        )


def pairs(task, name, order, values, maps, rows, totals):
    labels = {}
    for kind in ("reference", "stress"):
        for x, y in task["samples"][kind]:
            key = (task["aliases"][x], task["aliases"][y])
            check(key not in labels, "reused sample")
            labels[key] = kind
    for a, b in combinations(sorted(order), 2):
        row = rows.pop((name, a, b))
        kind = labels.pop((a, b), "other")
        mapped = maps[a]["ideal"]["period_fs"] - maps[b]["ideal"]["period_fs"]
        unit = maps[a]["logic"]["ticks"] - maps[b]["logic"]["ticks"]
        routed = max(values[a][:2]) - max(values[b][:2])
        result = (
            "tie"
            if not routed or not mapped
            else ("preserved" if (routed > 0) == (mapped > 0) else "reversal")
        )
        wide = result == "reversal" and min(abs(mapped), abs(routed)) > 50_000
        check(
            row["sample"] == kind
            and row["result"] == result
            and int(row["reversal_over_50ps"]) == wide
            and int(row["unit_difference"]) == unit
            and int(row["mapped_fs"]) == mapped
            and int(row["typical_slower_side_fs"]) == routed
            and (kind != "stress" or mapped * unit < 0),
            "wrong pair",
        )
        for key in (kind, "all"):
            totals[key][result] += 1
            totals[key]["both_over_50ps"] += int(wide)
            totals[key]["pairs"] += 1
    check(not labels, "missing sampled pair")


def mapped_limits(maps, book, data):
    """Keep early electrical warnings visible and test their effect on the decision."""
    warnings = {
        j: d["ideal"]["limit_violations"]
        for j, d in maps.items()
        if d["ideal"]["limit_violations"]
    }
    affected = set()
    touched = Counter()
    for key, task in book["tasks"].items():
        if set(task["jobs"]) & warnings.keys():
            affected.add(key)
            for rule, decision in task["votes"].items():
                if decision["chosen"] in warnings:
                    touched[rule] += 1
            # Retrospective check only. Keep both published choices fixed.
            a, b = (task["votes"][k]["chosen"] for k in ("mapped", "fitted"))
            check(a == b and a not in warnings, "both choices must survive removal")
            keep = [j for j in task["jobs"] if j not in warnings]
            rest = {
                j: [
                    data[j]["sides"][s]["views"][c]["period_fs"]
                    for c in ("tt", "ss", "ff")
                    for s in ("left", "right")
                ]
                for j in keep
            }
            check(losses(rest)[a] == 0, "a remaining setting changes the loss")
    print(
        "Mapped warnings",
        len(warnings),
        "sources",
        sum(warnings.values()),
        "limits",
        len(affected),
        "tasks",
        "policies",
        dict(touched),
        flush=True,
    )
    return warnings, affected, dict(touched)


def verify(name):
    phases, n, jobs, sinks, seal = SETS[name]
    root = HERE.parent / name
    base = root / "records"
    filters = name == "fir"
    raw = read(root / "predictions.json")
    check(hashlib.sha256(raw).hexdigest() == seal, "different choices")
    book = json.loads(raw)
    check(tuple(book["contexts"]) == COLUMNS, "changed context order")
    summary = json.loads(read(base / "summary.json"))
    check(summary["approved"] is summary["physical"] is False, "evidence class")
    if filters:
        check(
            summary["complete"] is True
            and not summary["qualification"]
            and summary["prior_attempt_differences"] == {"a": [], "b": []},
            "partial records",
        )
    data = reports(base, phases)
    maps = reports(base, ["map-" + k for k in "abcd"]) if filters else book["screen"]
    results = table(base / "tasks.csv", "task")
    samples = table(base / "timing.csv", "job")
    timing_cost = {k[0]: v["loss_fs"] for k, v in samples.items()} if filters else {}
    paired = table(base / ("pairs.csv.z" if filters else "pairs.csv"), "task", "a", "b")
    aliases = table(base / "aliases.csv", "task", "a", "b") if filters else {}
    votes = json.loads(
        read(base / ("offsets.json.z" if filters else "certificates.json.z"))
    )
    check(
        len(data) == len(samples) == jobs
        and len(results) == len(book["tasks"]) == n
        and maps.keys() == data.keys(),
        "wrong population",
    )
    counts = {
        k: Counter(
            {
                v: 0
                for v in (
                    "reversal",
                    "tie",
                    "preserved",
                    "task_excluded",
                    "both_over_50ps",
                    "pairs",
                )
            }
        )
        for k in ("all", "stress", "reference", "other")
    }
    grouped = defaultdict(list)
    changed = {}
    for label, task in book["tasks"].items():
        res = results[label,]
        refs = {}
        values = {}
        ids = {}
        for j in task["jobs"]:
            row = samples.pop((j,))
            check(
                row["task"] == label
                and set(row["labels"].split())
                == {k for k, v in task["aliases"].items() if v == j},
                "wrong alias",
            )
            # Four byte operands plus one more byte per AND, and ten returned bits.
            expected_sinks = sinks if filters else sinks + 8 * int(res["products"])
            values[j] = timing(data[j], maps[j], row, expected_sinks)
            ids[j] = row["map"]
            prior = refs.setdefault(ids[j], j)
            if filters and prior != j:
                duplicate = aliases.pop((label, prior, j))
                check(
                    duplicate["matched_periods"]
                    == duplicate["matched_both_layouts"]
                    == "1"
                    and values[j] == values[prior]
                    and all(
                        data[j]["sides"][side]["def_sha256"]
                        == data[prior]["sides"][side]["def_sha256"]
                        for side in ("left", "right")
                    ),
                    "layout alias",
                )
        costs = losses(values)
        if filters:
            for j in costs:
                check(int(timing_cost[j]) == costs[j], "source cost disagrees")
        decisions(res, task, costs, ids)
        pairs(task, label, task["jobs"], values, maps, paired, counts)
        a, b = res["mapped"], res["fitted"]
        if a != b:
            changed[label] = (values, a, b, ids)
        grouped[res["family" if filters else "products"]].append(res)
    check(
        not samples
        and not paired
        and not aliases
        and changed.keys() == votes.keys()
        and counts == summary["pairs"],
        "missing or extra samples",
    )
    stats = summary["overall"] if filters else summary
    rows = list(results.values())
    overall = summarize(rows)
    check(overall == stats["contrast" if filters else "primary"], "primary contrast")
    for key, sub in stats["policies"].items():
        check(policy(rows, key) == sub, "policy error " + key)
    if filters:
        flag = overall["total_fs"]
        sign = "equal" if not flag else "lower" if flag > 0 else "higher"
        check(summary["result_fitted_mean_loss"] == sign, "reversed outcome")
    for k, part in grouped.items():
        other = [r for r in rows if r not in part]
        if filters:
            for sub, unit in [
                (part, summary["families"][k]),
                (other, summary["leave_one_out"][k]),
            ]:
                check(
                    summarize(sub) == unit["contrast"]
                    and all(
                        policy(sub, r) == unit["policies"][r] for r in stats["policies"]
                    ),
                    "family result",
                )
        else:
            check(summarize(other) == summary["leave_out"][k], "accumulator omission")
    warnings, affected, touched = mapped_limits(maps, book, data)
    if filters:
        check(
            len(warnings) == 32
            and sum(warnings.values()) == 61
            and affected == {"f6v" + str(i) for i in range(8)}
            and not touched,
            "different map diagnostics",
        )
    else:
        check(not warnings, "unexpected accumulator warning")
    print(
        name,
        jobs * 6,
        "views",
        len(changed),
        "new decisions",
        overall["total_fs"],
        "fs",
        flush=True,
    )
    certify(base, filters, changed, votes, n, overall["total_fs"], summary)
    return overall


def certify(base, filters, changed, votes, n, initial, summary):
    intervals = table(base / "intervals.csv", "unit", "settings", "radius_ps")
    if not filters:
        old = json.loads(read(base / "envelopes.json.z"))["first_mean_zero"]
    for identity in ("source", "mapped"):
        for method, part in PARTS.items():
            key = identity + "-" + method
            witnesses = []
            totals = {ps: [0, 0] for ps in RADII}
            for label, (timing, a, b, maps) in changed.items():
                ids = maps if identity == "mapped" else {j: j for j in maps}
                ranges, lo, hi = confirm_pair(
                    timing, a, b, ids, part, votes[label][key]
                )
                witnesses.append((lo, hi))
                for ps, (low, high) in ranges.items():
                    totals[ps][0] += low
                    totals[ps][1] += high
            for ps, pair in totals.items():
                row = intervals.pop((identity, method, str(ps)))
                check(
                    int(row["tasks"]) == n
                    and pair
                    == [
                        int(row["sum_" + side + "_quarter_fs"])
                        for side in ("low", "high")
                    ],
                    "wrong interval",
                )
            if filters:
                answer = summary["roots"][key]
            else:
                # The earlier archive stores a wider affine segment and
                # the opposite orientation. Check both endpoint sums too.
                item = old[key]
                r = 4000 * Fraction(item["radius_ps"])
                left, right = ceil(r) - 1, ceil(r)
                values = [
                    sum(lo.upper(k) for lo, _ in witnesses) for k in (left, right)
                ]
                answer = {
                    "sum_fs": initial,
                    "tie": {
                        "quarter_fs": str(r),
                        "radius_ps": item["radius_ps"],
                        "bracket": [left, right],
                        "values": values,
                    },
                }
                check(
                    item["sums"]
                    == [
                        -sum(lo.upper(k) for lo, _ in witnesses)
                        for k in item["bracket"]
                    ],
                    "earlier bracket",
                )
            r = confirm_root(witnesses, initial, answer)
            print(key, str(r), "ps", flush=True)
    check(not intervals, "extra intervals")


if __name__ == "__main__":
    for k in SETS:
        verify(k)
