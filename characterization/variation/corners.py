"""Reconstruct the published comparison from the lane table without a simulator.

This certificate is specific to the fully observed, registered sample.  Use
verify.py for the voltage histories. No analysis helpers are imported here.
"""

import argparse
import csv
import json
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations, product
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / "records" / "paths"
REPORT = ROOT / "corners.json"
PLAN = "ef8a2a84af917eddb5d9fd20c4abd607df083e7615fe37f04edda5388425ca83"
INDEX = "3f25f279d31ba438ba2138167002676e5de814b6ce30cf0c40f2fcbd9a5ef171"
NAMES = ("direct", "signed", "binary", "skew")
LAYOUTS = ("four", "exchange4")
CARDS = ("nominal", "global", "local")
RULES = ("setup_period_fs", "propagation_fs")
POLICIES = NAMES + RULES
PAIR = "pair_only"
PROBES = {"a": "w47102-4", "b": "w12610-4", "c": "w57794-4"}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path, pin=None):
    payload = path.read_bytes()
    check(not pin or sha256(payload).hexdigest() == pin, "identity")
    return json.loads(payload)


def rows(name):
    with (ROOT / name).open(newline="") as f:
        for row in csv.DictReader(f):
            arm, card, i = row["level"], row["card"], int(row["index"])
            check(
                row["evidence"] == "simulation"
                and row["probe"] == PROBES[arm]
                and card in CARDS,
                "scope",
            )
            if card == "nominal":
                check(i == 0 and row["seed"] == "1013", "nominal")
            else:
                seed = sha256(f"sv-variation-paths-v1/{i}".encode()).hexdigest()
                check(
                    0 <= i < 24
                    and int(row["seed"]) == 1 + int(seed[:12], 16) % 2000000000,
                    "seed",
                )
            yield (arm, card, i), row


def limits(series):
    vals = list(series)
    return [min(vals), max(vals)]


def order(a, b):
    values = [u - v for u, v in product(a, b)]
    return -1 if max(values) < 0 else 1 if min(values) > 0 else 0


def winner(scores):
    seq = sorted(scores, key=scores.get)
    check(scores[seq[0]] < scores[seq[1]], "static tie")
    return seq[0]


def extract(plan, index):
    panels = defaultdict(dict)
    for key, r in rows("lanes.csv"):
        mode = r["assignment"]
        arm, card, i = key
        tag = mode + "/" + arm
        src = plan["panels"][tag]
        panel = index[tag]
        lane = int(r["lane"])
        by_id = panels[key, mode]
        check(
            mode in LAYOUTS and lane in range(6, 14) and lane not in by_id,
            "lane identity",
        )
        site = src["lanes"][lane - 6]
        (d,) = [p for p in panel["draws"] if p["card"] == card and p["index"] == i]
        ends = [int(r[f"observed_{s}_fs"]) for s in ("lo", "hi")]
        check(
            r["qualified"] == "True"
            and d["qualified"] is True
            and panel["approved"] is panel["physical"] is False
            and panel["schedule"] == PLAN
            and int(r["run"]) == int(panel["run"])
            and r["archive_commit"] == panel["archive"]
            and int(r["seed"]) == d["seed"]
            and 0 < ends[0] <= ends[1]
            and ends == d["intervals_fs"][lane - 6],
            "unbound reading",
        )
        check(
            site["lane"] == lane
            and site["method"] == r["method"]
            and all(int(r[k]) == site[k] for k in RULES),
            "unbound static forecast",
        )
        by_id[lane] = (r["method"], ends, *[int(r[k]) for k in RULES])
    check(len(panels) == 294, "layout census")
    return panels


def calculate(lanes, mode):
    check(
        Counter(r[0] for r in lanes.values()) == dict.fromkeys(NAMES, 2), "two copies"
    )
    grouped = defaultdict(list)
    for n, delay, setup, propagation in lanes.values():
        grouped[n].append([delay, [setup] * 2, [propagation] * 2])
    columns = []
    for j in range(3):
        columns.append(
            {n: [max(copy[j][e] for copy in grouped[n]) for e in (0, 1)] for n in NAMES}
        )
    box = columns[0]
    choice = {n: n for n in NAMES}
    for rule, scores in zip(RULES, columns[1:], strict=True):
        choice[rule] = winner(scores)
    choice[PAIR] = "skew" if mode == "four" else "binary"
    signs = {n + "/" + m: order(box[n], box[m]) for n, m in combinations(NAMES, 2)}
    check(signs["binary/skew"] == (1 if mode == "four" else -1), "pair direction")
    options = []
    for ends in product(*(box[n] for n in NAMES)):
        sample = dict(zip(NAMES, ends, strict=True))
        best = min(ends)
        options.append({k: sample[n] - best for k, n in choice.items()})
    return signs, choice, options


def summarize(seq):
    return {
        "range_fs": limits(x for a in seq for x in a),
        "sum_fs": [sum(x) for x in zip(*seq, strict=True)],
        "positive": sum(a > 0 for a, b in seq),
        "negative": sum(b < 0 for a, b in seq),
        "zero": sum(a == b == 0 for a, b in seq),
        "includes_zero": sum(a <= 0 <= b for a, b in seq),
    }


def compute():
    plan = read(HERE / "schedule.json", PLAN)
    index = read(ROOT / "index.json", INDEX)
    result = read(ROOT / "results.json")
    check(
        result["physical"]
        is result["approved"]
        is result["training_admission"]
        is False
        and result["schedule"] == PLAN
        and result["index"] == INDEX,
        "evidence class",
    )
    panels = extract(plan, index)
    rows_by_id = {}
    for key, r in rows("decisions.csv"):
        policy = r["policy"]
        check(
            (key, policy) not in rows_by_id and policy in POLICIES, "duplicate decision"
        )
        rows_by_id[key, policy] = r
    check(len(rows_by_id) == 882, "decision census")
    series = {}
    totals = Counter()
    for arm, card in product(PROBES, CARDS):
        n = 1 if card == "nominal" else 24
        profile = result["levels"][arm]["profiles"][card]
        report = defaultdict(list)
        switches = Counter()
        counts = Counter()
        for i in range(n):
            key = arm, card, i
            left, right = [calculate(panels[key, mode], mode) for mode in LAYOUTS]
            agreement = {k: v * right[0][k] for k, v in left[0].items()}
            flags = Counter(agreement.values())
            totals.update(flags)
            counts.update(flags)
            grid = [
                {k: a[k] + b[k] for k in (*POLICIES, PAIR)}
                for a, b in product(left[2], right[2])
            ]
            check(len(grid) == 256, "corner count")
            for p in (*POLICIES, PAIR):
                span = limits(row[p] for row in grid)
                report[p].append(span)
                if p == PAIR:
                    continue
                obs = rows_by_id[key, p]
                check(
                    obs["pair_test"] == "supported"
                    and obs["veto"] == "0"
                    and int(obs["reversed"]) == flags[-1]
                    and int(obs["overlap"]) == flags[0]
                    and obs["original_choice"] == left[1][p]
                    and obs["exchanged_choice"] == right[1][p]
                    and [
                        int(obs["total_excess_min_fs"]),
                        int(obs["total_excess_max_fs"]),
                    ]
                    == span,
                    "different action or regret",
                )
            for p, q in ((PAIR, RULES[0]), (PAIR, RULES[1]), (RULES[1], RULES[0])):
                report[p + "_minus_" + q].append(
                    limits(row[p] - row[q] for row in grid)
                )
            for m, panel in zip(LAYOUTS, (left, right), strict=True):
                switches[m + "/pair_forced_loss"] += int(
                    min(a[PAIR] for a in panel[2]) > 0
                )
                for name in NAMES:
                    switches[m + "/" + name + "/forced_best"] += int(
                        all(
                            max(a[name] - a[k] for a in panel[2]) < 0
                            for k in NAMES
                            if k != name
                        )
                    )
        aggregate = {p: summarize(seq) for p, seq in report.items()}
        for p in POLICIES:
            ref = profile["paired_excess"][p]
            check(
                ref["range_fs"] == aggregate[p]["range_fs"]
                and ref["sum_fs"] == aggregate[p]["sum_fs"]
                and ref["forced_positive"] == aggregate[p]["positive"]
                and ref["guaranteed_zero"] == aggregate[p]["zero"],
                "nonmatching aggregates",
            )
        check(
            profile["joint"] == {"supported": n, "opposite": 0, "overlap": 0, "veto": 0}
            and [profile["across"][k] for k in ("reversal", "overlap", "same")]
            == [counts[k] for k in (-1, 0, 1)],
            "different totals",
        )
        series[arm + "/" + card] = {
            "n": n,
            "counts": dict(switches),
            "costs": aggregate,
        }
    check(result["largest"]["decision"] == "met", "primary status")
    return {
        "schema": "sv-variation-corners-1",
        "schedule": PLAN,
        "index": INDEX,
        "physical": False,
        "approved": False,
        "training_admission": False,
        "paired_grids": 147,
        "endpoint_vectors": 147 * 256,
        "reversals": totals[-1],
        "overlap": totals[0],
        "same": totals[1],
        "profiles": series,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    obj = compute()
    payload = (json.dumps(obj, sort_keys=True, indent=2) + "\n").encode()
    if args.record:
        with REPORT.open("xb") as f:
            f.write(payload)
    check(REPORT.read_bytes() == payload, "report differs")
    print("Checked", obj["endpoint_vectors"], "corners", sha256(payload).hexdigest())
