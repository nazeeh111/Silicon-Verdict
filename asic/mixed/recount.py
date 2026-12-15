"""Recompute every mixed-chip comparison from endpoint slacks and the individual replies.

Requires only Python. Does not call the transfer scorer, graph reader or timing runner.
Use the separate raw replay to authenticate the stated paths against OpenSTA.
"""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from itertools import pairwise
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / "records"
CORNERS = ("tt", "ff", "ss")
TESTS = ("target", *(f"draw{k}" for k in range(8)))
LIMIT = 50000
PERIOD = 20000000
METHODS = (("prefix", "wallace"), ("learned", "signed"))
FAMILIES = ("product", "filter")
ORDERS = {"mixed": (0, 1, 1, 0), "swapped": (1, 0, 0, 1)}
FIELDS = (
    "layout",
    "family",
    "case",
    "corner",
    "first",
    "second",
    "status",
    "stable",
    "a0_fs",
    "a1_fs",
    "b0_fs",
    "b1_fs",
    "control_fs",
    "delta_fs",
    "winner",
    "forecast",
    "loss_fs",
    "pair_gap_fs",
    "cross_gap_fs",
    "above_controls_fs",
    "local_ok",
    "cross_ok",
)


def need(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def data(folder, name):
    return json.loads((folder / name).read_bytes())


def endpoints(view):
    maximum = view["tables"]["data_max"]
    held = view["tables"]["held_max"]
    need(
        set(maximum) == set(map(str, range(96)))
        and set(held) == set(map(str, (*range(112), *range(116, 120), 121, 122, 123))),
        "unexpected endpoint coverage",
    )

    def period(x):
        z = PERIOD - x["slack_fs"]
        need(z == x["fs"] and z > 0 and type(z) is int, "slack reconstruction")
        return z

    start = (0, 16, 32, 48, 64, 72, 80, 88, 96)
    out = []
    for a, b in pairwise(start):
        checks = [maximum[str(i)] for i in range(a, b)]
        need(all(a <= r["launch"] < b for r in checks), "wrong launching lane")
        out.append(max(map(period, checks)))
    control = max(period(r) for k, r in held.items() if int(k) >= 96)
    calibration = max(period(r) for k, r in held.items() if int(k) >= 112)
    need(
        (view["period_fs"], view["control_fs"], view["calibration_fs"])
        == (out, control, calibration),
        "period table",
    )
    return out, control


def score(values, overhead, predicted):
    need(
        len(values) == 4 and all(type(t) is int and t > 0 for t in values),
        "four periods",
    )
    a, b = values[:2], values[2:]
    delta = max(a) - max(b)
    winner = 0 if delta < 0 else 1 if delta > 0 else None
    side = predicted if predicted is not None else winner
    sign = (-1, 1)[int(side == 1)]
    head = min(values) - overhead
    gaps = [u - v for u in a for v in b]
    paired = gaps[::3]
    gap = min(sign * g for g in paired)
    all_gap = min(sign * g for g in gaps)
    return {
        "copies_fs": [a, b],
        "worst_fs": [max(a), max(b)],
        "first_minus_second_fs": delta,
        "control_fs": overhead,
        "winner": winner,
        "prediction": predicted,
        "excess_fs": None
        if predicted is None
        else max(a if predicted == 0 else b) - min(max(a), max(b)),
        "paired_differences_fs": paired,
        "all_differences_fs": gaps,
        "headroom_fs": head,
        "paired_lower_fs": gap,
        "all_lower_fs": all_gap,
        "clear_paired": head > LIMIT and gap > LIMIT,
        "clear_all": head > LIMIT and all_gap > LIMIT,
        "clear_worst": head > LIMIT and abs(delta) > LIMIT,
        "agrees": None if predicted is None else predicted == winner,
    }


def analyze(layout, record, paths, lock):
    study = record["study"]
    need(
        study["mode"] == layout
        and record["physical"]
        is record["approved"]
        is study["physical"]
        is study["approved"]
        is study["qualified"]
        is False
        and record["decision"] == "HOLD",
        "wrong domain",
    )
    need(
        study["plan"] == lock["plan"]
        and study["input"] == record["design"] == paths["design"]
        and set(record["timing"]) == set(CORNERS)
        and set(paths["tests"]) == set(TESTS)
        and set(study["families"]) == set(FAMILIES),
        "trial inventory",
    )
    base = {c: endpoints(record["timing"][c]) for c in CORNERS}
    asked = set()
    answers = study["queries"]
    rows = []
    details = {}
    for i, f in enumerate(FAMILIES):
        left, right = METHODS[i]
        template = ORDERS[layout]
        ids = [[4 * i + j for j, t in enumerate(template) if t == k] for k in (0, 1)]
        need(
            [METHODS[i][t] for t in template]
            == lock["mapping"][layout][i * 4 : i * 4 + 4],
            "unregistered assignment",
        )
        order = ids[0] + ids[1]
        old = study["families"][f]
        need(
            ids == old["replicas"]
            and old["methods"] == [left, right]
            and set(old["limits"]) == set(CORNERS)
            and set(old["trials"]) == set(TESTS),
            "copy mapping",
        )
        findings = {}
        for n, label in enumerate(("worst", *TESTS)):
            expected = i if n == 0 else 1 - i if n == 1 else None
            named = None if not n else old["trials"][label]
            views = {}
            available = matched = 0
            group = (
                4 if not n else sum(lane in paths["stable"][label] for lane in order)
            )
            if n:
                for lane in order:
                    r = paths["tests"][label][lane]
                    need(
                        r["lane"] == lane
                        and r["status"] in ("stable", "unresolved")
                        and (r["status"] == "stable")
                        == (lane in paths["stable"][label]),
                        "missing path",
                    )
                need(
                    named["command"] == lock["commands"][n - 1]
                    and named["expected"] == expected,
                    "different stimulus",
                )
            for c, (periods, control) in base.items():
                values = []
                for lane in order:
                    if not n:
                        values.append(periods[lane])
                    elif lane in paths["stable"][label]:
                        tag = f"{label}-{lane}-{c}"
                        need(tag in answers and tag not in asked, "absent query")
                        asked.add(tag)
                        a = answers[tag]
                        available += 1
                        if a["status"] == "exact":
                            matched += 1
                            values.append(a["fs"])
                        else:
                            need(a["fs"] is None, "unusable period")
                            values.append(None)
                    else:
                        values.append(None)
                fixed = [layout, f, label, c, left, right]
                fmt = {None: None, 0: left, 1: right}.__getitem__
                if None in values:
                    rows.append(
                        [
                            *fixed,
                            "unresolved",
                            group,
                            *values,
                            control,
                            None,
                            None,
                            fmt(expected),
                            None,
                            None,
                            None,
                            None,
                            None,
                            None,
                        ]
                    )
                    continue
                v = score(values, control, expected)
                views[c] = v
                rows.append(
                    [
                        *fixed,
                        "complete",
                        group,
                        *values,
                        control,
                        v["first_minus_second_fs"],
                        fmt(v["winner"]),
                        fmt(expected),
                        v["excess_fs"],
                        v["paired_lower_fs"],
                        v["all_lower_fs"],
                        v["headroom_fs"],
                        v["clear_paired"],
                        v["clear_all"],
                    ]
                )
            if n:
                uniform = (
                    len(views) == 3
                    and len({v["winner"] for v in views.values()}) == 1
                    and views["tt"]["winner"] is not None
                )
                predicted = (
                    None
                    if expected is None
                    else uniform and views["tt"]["winner"] == expected
                )
                checks = {
                    "stable": group,
                    "matched": matched,
                    "views": views,
                    "complete": len(views) == 3,
                    "uniform": uniform,
                    "predicted_direction": predicted,
                    "clear": uniform and all(v["clear_paired"] for v in views.values()),
                    "all_copies": uniform
                    and all(v["clear_all"] for v in views.values()),
                    "worst_excess_fs": None
                    if len(views) != 3 or expected is None
                    else max(v["excess_fs"] for v in views.values()),
                }
                need(
                    available == 3 * group
                    and all(named[k] == v for k, v in checks.items()),
                    "trial mismatch " + label,
                )
                findings[label] = checks
            else:
                need(views == old["limits"], "wrong unconditional prediction")
                findings[label] = views
        worst = findings["worst"]
        target = findings["target"]
        match = worst["tt"]["winner"] == i
        tests = {
            "held_prediction_match": match,
            "activation_transferred": target["stable"] == 4,
            "two_orders": match and target["predicted_direction"],
            "target_screen": target["clear"],
            "all_extreme_separations": all(v["clear_all"] for v in worst.values()),
        }
        need(all(old[k] == value for k, value in tests.items()), "score flags")
        details[f] = {
            **tests,
            "worst_delta_fs": worst["tt"]["first_minus_second_fs"],
            "worst_loss_fs": worst["tt"]["excess_fs"],
            "target_delta_fs": target["views"]
            .get("tt", {})
            .get("first_minus_second_fs"),
            "target_lower_fs": None
            if not target["complete"]
            else min(
                min(v["headroom_fs"], v["paired_lower_fs"])
                for v in target["views"].values()
            ),
            "target_cross": target["all_copies"],
            "controls": {
                k: sum(findings[t][k] for t in TESTS[1:])
                for k in ("complete", "uniform", "clear", "all_copies")
            },
        }
    need(
        asked == answers.keys()
        and len(rows) == 60
        and all(len(row) == len(FIELDS) for row in rows),
        "missing or surplus row",
    )
    return rows, {
        "queries": dict(Counter(v["status"] for v in answers.values())),
        "families": details,
    }


def recount():
    lock = data(HERE, "inputs.json")
    identity = sha((HERE / "inputs.json").read_bytes())
    need(sha((HERE / "plan.md").read_bytes()) == lock["plan"], "unknown study plan")
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(FIELDS)
    summary = {
        "registration": identity,
        "evidence": "asic_static_timing",
        "approved": False,
        "physical": False,
        "layouts": {},
    }
    for mode in ORDERS:
        folder = ROOT / mode
        record = data(folder, "result.json")
        need(
            record["design"] == identity
            and record["graph"] == sha((folder / "chains.json").read_bytes()),
            "incorrect graph",
        )
        rows, s = analyze(mode, record, data(folder, "chains.json"), lock)
        writer.writerows(rows)
        summary["layouts"][mode] = {
            **s,
            "input": sha((folder / "result.json").read_bytes()),
        }
    table = buf.getvalue().encode()
    summary["table"] = sha(table)
    return summary, table


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    report, table = recount()
    for file, body in (
        ("contrasts.csv", table),
        (
            "replication.json",
            (json.dumps(report, sort_keys=True, indent=2) + "\n").encode(),
        ),
    ):
        out = ROOT / file
        if args.record:
            with out.open("xb") as stream:
                stream.write(body)
        need(out.read_bytes() == body, "different comparison")
    print(json.dumps(report["layouts"]))
