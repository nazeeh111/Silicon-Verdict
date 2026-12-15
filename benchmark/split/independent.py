"""Reconstruct paired choices from the instruction lists and endpoint slack vectors.

This reader does not import the generator, ranking code, workflow or aggregation
modules. It shares the input records. No EDA invocation or physical measurement.
"""

import argparse
import csv
import hashlib
import json
from collections import Counter
from decimal import Decimal as D
from decimal import localcontext
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "records"
PROGRAM = "67df357ca52249c10b895404cb544f3e6e5d6822919529788428e8f25b8aa1c7"
PICKS = {
    "north": "edcd592deda381d2e73b704232eb1fc236f769836e690a667bf1f4de6d568598",
    "south": "6d238e5ec04fcb9facafc65903dd3ab3ca01d225b8319b3dd2241e6994ea9baa",
}
LABELS = [
    "direct",
    "binary",
    "signed",
    "skew",
    "shared",
    "joint",
    "analytic",
    "learned",
    "split",
]
RULES = [
    "learned",
    "analytic",
    "corrected",
    "prior",
    "conventional",
    "split",
    "anchor",
    "adaptive",
]


def require(ok, why):
    if not ok:
        raise ValueError(why)


def unique(pairs):
    record = dict(pairs)
    require(len(pairs) == len(record), "duplicate key")
    return record


def read(file, pin=None):
    data = file.read_bytes()
    if pin:
        require(hashlib.sha256(data).hexdigest() == pin, "changed commitment")
    raw = json.loads(data, object_pairs_hook=unique)
    require(raw["physical"] is False and raw["approved"] is False, "wrong evidence")
    return raw


def coefficients(program):
    """Each row denotes the two basis-vector responses modulo 256."""
    states = [(1, 0), (0, 1)]
    for op, a, b in program["ops"]:
        require(type(a) is type(b) is int and 0 <= a < len(states), "source register")
        x, y = states[a]
        if op in ("+", "-"):
            require(0 <= b < len(states), "second register")
            u, v = states[b]
            if op == "-":
                u, v = -u, -v
            x, y = x + u, y + v
        else:
            require(
                op == "<<" and 0 <= b <= 7 or op == "*" and 0 <= b < 256,
                "linear instruction",
            )
            m = b if op == "*" else 2**b
            x, y = x * m, y * m
        states.append((x % 256, y % 256))
    return states[-1]


def period(scene):
    """Every clocked path is checked against 20 ns, recorded in femtoseconds."""
    for check in ("hold", "setup"):
        values = scene[check + "_slack_fs"]
        require(len(values) == 8 and all(type(n) is int for n in values), "slack shape")
        port, bit = scene[check + "_path"]
        require(
            port in {f"bank{a}{b}" for a in "AB" for b in range(8)}
            and type(bit) is int
            and 0 <= bit < 8
            and values[bit] == min(values),
            "limiting endpoint",
        )
    objective = max(20_000_000 - n for n in scene["setup_slack_fs"])
    require(objective > 0 and scene["period_fs"] == objective, "setup period")
    require(min(scene["hold_slack_fs"]) == scene["hold_fs"], "hold margin")
    return objective


def qualified(scene):
    if scene.get("missing") is True:
        require(scene["reason"].strip(), "undocumented failure")
        return None
    conn = scene["connectivity"]
    require(
        conn["nodes"] >= conn["terminals"] >= 2 * scene["nets"] > 0
        and scene["nets"] == conn["nets"]
        and conn["resistors"] > 0
        and scene["cells"] > 0
        and set(scene["views"]) == {"ff", "tt", "ss"},
        "invalid network",
    )
    failed = any(conn[k] for k in ("different_pins", "disconnected", "sta_exceptions"))
    failed |= bool(scene["drc"] or scene["antenna"])
    tt = None
    for name, v in scene["views"].items():
        reading = period(v)
        if name == "tt":
            tt = reading
        failed |= (
            reading > 20_000_000
            or v["hold_fs"] < 0
            or v["limit_violations"] != 0
            or v["missing_checks"] is not False
            or v["signal_annotation"] is not True
        )
    if failed:
        return None
    require(scene["eligible"] is True, "unexplained exclusion")
    return tt


def order():
    def key(task):
        return hashlib.sha256(("sv-gain-v1|" + task).encode()).digest()

    whole = sorted((f"k{x}x{y}" for x, y in combinations(range(65, 96, 2), 2)), key=key)
    return {"north": whole[32:76], "south": whole[76:]}


def rows(base, side, phase, tasks):
    sample = read(base / side / (phase + ".json"))
    require(sample["phase"] == phase, "wrong phase")
    table = {(q["task"], q["method"]): q for q in sample["panel"]}
    require(
        len(table) == len(sample["panel"])
        and set(table) == {(t, j) for t in tasks for j in LABELS},
        "wrong grid",
    )
    return table


def prepare(base=ROOT):
    book = read(base / "programs.json", PROGRAM)
    require(book["cohorts"] == order() and book["methods"] == LABELS, "wrong cohort")
    by_task = {}
    choices = {}
    for part, names in order().items():
        planned = read(base / part / "partners.json", PICKS[part])["cases"]
        pre = rows(base, part, "prepare", names)
        require(set(planned) == set(names), "missing plan")
        for task in names:
            pair = tuple(map(int, task[1:].split("x")))
            costs = {}
            for label in LABELS:
                program = book["programs"][task][label]
                row = pre[task, label]
                require(
                    coefficients(program) == pair
                    and program["source"] == row["rtl"]
                    and row["proof"] is True,
                    "unverified logic",
                )
                costs[label] = period(row["ideal"])
            answers = {}
            for rule in RULES:
                a, b = book["choices"][task]["pairs"][rule]
                require(pre[task, a]["rtl"] != pre[task, b]["rtl"], "duplicate source")
                pick = b if costs[b] < costs[a] else a
                require(
                    planned[task][rule]
                    == {
                        "partners": [a, b],
                        "mapped_fs": [costs[a], costs[b]],
                        "select": pick,
                    },
                    "selection drift",
                )
                answers[rule] = pick
            by_task[task] = {k: pre[task, k] for k in LABELS}
            choices[task] = answers
    print(
        "Checked",
        len(by_task) * 9,
        "programs and",
        len(choices) * 8,
        "pre-layout decisions",
        flush=True,
    )
    return by_task, choices


def close(actual, expected):
    if expected is None:
        return actual is None
    return actual is not None and abs(D(str(actual)) - expected) <= D("1e-11")


def compare(by_task, choices, results, targets):
    require(len(results["records"]) == 88, "report length")
    counts = Counter()
    metrics = {rule: [] for rule in RULES}
    paircost = {}
    for t, row in zip(by_task, results["records"], strict=True):
        prices = targets[t]
        require(row["task"] == t and set(prices) == set(LABELS), "task identity")
        eligible = [x for x in prices.values() if x is not None]
        best = min(eligible, default=None)
        complete = len(eligible) == len(LABELS)
        require(
            row["complete"] is complete and row["best_available_fs"] == best, "winner"
        )
        for rule, which in choices[t].items():
            x = row["policies"]["pair_" + rule]
            cost = prices[which]
            expected = D(100) * (D(cost) / D(best) - 1) if complete else None
            require(
                x["choice"] == which
                and x["period_fs"] == cost
                and x["rtl"] == by_task[t][which]["rtl"]
                and x["mapped"] == by_task[t][which]["mapped"]
                and close(x["regret_pct"], expected),
                "recorded action",
            )
            if complete:
                metrics[rule].append(expected)
        delta = None
        x, y = [prices[choices[t][p]] for p in ("split", "learned")]
        if None not in (x, y):
            counts["wins" if x < y else "losses" if x > y else "ties"] += 1
            if complete:
                delta = D(100) * (x - y) / D(best)
        else:
            counts["unavailable"] += 1
        paircost[t] = delta
    for rule, values in metrics.items():
        n = len(values)
        typical = sum(values) / n if n else None
        x = results["policies"]["pair_" + rule]
        require(
            x["usable"] == n
            and close(x["conditional_mean_pct"], typical)
            and close(x["mean_regret_pct"], typical if n == 88 else None),
            "population mean",
        )
    primary = results["contrasts"]["split_minus_learned"]
    good = {k: v for k, v in paircost.items() if v is not None}
    n = len(good)
    require(
        results["withheld"] is (n != 88)
        and results["complete"] == n == primary["usable"],
        "withholding",
    )
    require(
        all(counts[key] == primary[key] for key in ("wins", "ties", "losses")),
        "pair counts",
    )
    total = sum(good.values())
    require(
        close(primary["full_delta_pp"], total / n if n == 88 else None),
        "full paired cost",
    )
    summary = primary["complete_tasks"]
    if n:
        require(
            close(summary["mean_pp"], total / n)
            and close(summary["worst_pp"], max(good.values()))
            and summary["worst_task"] == max(good, key=good.get),
            "extrema",
        )
        if n > 1:
            lo, hi = summary["leave_one_out"]
            require(
                close(lo, (total - max(good.values())) / (n - 1))
                and close(hi, (total - min(good.values())) / (n - 1)),
                "leave-one-out",
            )
    else:
        require(summary is None, "no eligible choices")
    print(
        "Primary contrast",
        dict(counts),
        "complete",
        n,
        "mean difference (pp)",
        f"{total / n:.8f}" if n == 88 else "withheld",
    )


def score(base=ROOT):
    by_task, choices = prepare(base)
    targets = {t: {} for t in by_task}
    with (base / "costs.csv").open(newline="") as file:
        costs = list(csv.DictReader(file))
    table = {(r["task"], r["method"]): r for r in costs}
    require(len(table) == len(costs) == 792, "incomplete table")
    for part, names in order().items():
        left = rows(base, part, "left", names)
        right = rows(base, part, "right", names)
        for t in names:
            for label in LABELS:
                invoice = table[t, label]
                benchmark = by_task[t][label]
                require(
                    invoice["rtl"] == benchmark["rtl"]
                    and invoice["mapped"] == benchmark["mapped"]
                    and int(invoice["mapped_fs"]) == period(benchmark["ideal"]),
                    "CSV source",
                )
                both = []
                for key, sheet in (("left", left), ("right", right)):
                    observed = sheet[t, label].copy()
                    raw = observed.pop(key)
                    require(observed == benchmark, "preparation changed")
                    p = qualified(raw)
                    require(
                        (
                            invoice[key] == str(p)
                            if p is not None
                            else invoice[key] == ""
                        )
                        and bool(json.loads(invoice[key + "_issues"])) == (p is None),
                        "orientation eligibility",
                    )
                    both.append(p)
                tmax = max(both) if None not in both else None
                require(
                    invoice["target"] == (str(tmax) if tmax else ""),
                    "missing orientation penalty",
                )
                targets[t][label] = tmax
    report = read(base / "result.json")
    require(
        report["decisions"] == PICKS and report["sources"] == PROGRAM,
        "wrong committed choices",
    )
    with localcontext() as context:
        context.prec = 50
        compare(by_task, choices, report["scores"], targets)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--preflight", action="store_true")
    args = cli.parse_args()
    if args.preflight:
        prepare()
    else:
        score()
