"""Replay live placement choices from the release without importing the writer.

The reader checks scalar path functions and independently decides every
prefix. It opens deferred records only when --audit is supplied.
"""

import argparse
import hashlib
import itertools
import json
import re
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import check_decisions as judge
import check_graph as graphs

LABELS = ["Direct", "Fold", "Delta", "Butterfly"]
SEEDS = ["17", "53", "97"]
R = F(1, 100)
BAND = judge.MAIN
check = judge.check


def sha(data):
    return hashlib.sha256(data).hexdigest()


def key(obj):
    return sha(
        (json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + "\n").encode(
            "ascii"
        )
    )


def causes(table, band, rho, tol):
    matrix = {}
    for m, row in table.items():
        failed = []
        if judge.flat(row):
            for n, v in table.items():
                if (
                    m != n
                    and all(v.values())
                    and judge.ratio(judge.flat(row), judge.flat(v), band, rho) > 1 + tol
                ):
                    failed.append(n)
        matrix[m] = failed
    return matrix


def unreported(table, name):
    return [name, next(s for s in table[name] if not table[name][s])]


def next_step(table, band=BAND, rho=R, tol=F(0)):
    blocked = causes(table, band, rho, tol)
    alive = [m for m in table if not blocked[m]]
    if not alive:
        return "impossible", None, None, alive
    unopened = [m for m, v in table.items() if not judge.flat(v)]
    if unopened:
        return "continue", None, unreported(table, unopened[0]), alive
    costs = {}
    for m in alive:
        if all(table[m].values()):
            costs[m] = max(
                (
                    (judge.ratio(judge.flat(table[m]), judge.flat(row), band, rho), j)
                    for j, row in table.items()
                    if j != m
                ),
                key=lambda item: item[0],
            )
    successful = [m for m, (factor, _) in costs.items() if factor <= 1 + tol]
    if successful:
        winner = min(successful, key=lambda n: max(1, costs[n][0]))
        return "certified", winner, None, alive
    if costs:
        ask = costs[min(costs, key=lambda n: costs[n][0])][1]
    else:
        ask = min(alive, key=lambda n: judge.maximum(judge.flat(table[n]), F(1)))
    return "continue", None, unreported(table, ask), alive


def impossible(table, info, band, rho, tol):
    # For the published study, exhaust every possible set of completed
    # blockers, including those completed simply as a by-product.
    keep = info["add"]
    total = info["jobs"]
    check(set(keep) == set(info["blockers"]) == set(table), "blocking rows")
    check(total == sum(map(len, keep.values())), "blocking count")
    for m, report in info["blockers"].items():
        other = report["rival"]
        s = report["job"]
        check(
            len(set(keep[m])) == len(keep[m]) and all(table[m][k] for k in keep[m]),
            "bad reports",
        )
        check(
            m != other and s in keep[m] and set(keep[other]) == set(table[other]),
            "incomplete blocker",
        )
        a, b = report["line"]
        x = F(report["scale"])
        check(band[0] <= x <= band[1] and [a, b] in table[m][s], "blocking job")
        high = a + b * x * (1 + rho)
        low = judge.maximum(judge.flat(table[other]), x * (1 - rho))
        check(
            high
            == judge.maximum(judge.flat(table[m]), x * (1 + rho))
            == F(report["time_ps"]),
            "blocking time",
        )
        check(
            high / low == F(report["factor"]) and high > (1 + tol) * low,
            "blocking ratio",
        )
    blocked = causes(table, band, rho, tol)
    full = [k for k, v in table.items() if all(v.values())]
    check(len(full) <= 16, "enumeration limit")
    cost = min(
        len(table) + sum(len(table[m]) - 1 for m in chosen)
        for size in range(2, len(full) + 1)
        for chosen in itertools.combinations(full, size)
        if all(set(chosen).intersection(c) for c in blocked.values())
    )
    check(cost == total, "cheaper disproof")


def terminal(table, doc, policy):
    rho, tol = F(policy["local"]), F(policy["excess"])
    band = F(policy["lo"]), F(policy["hi"])
    state, winner, step, eligible = next_step(table, band, rho, tol)
    check(
        doc["policy"] == policy
        and not step
        and doc["status"] == state
        and doc["choice"] == winner,
        "wrong conclusion",
    )
    check(doc["next"] is None and eligible == doc["eligible"], "conclusion set")
    check(
        doc["observed"] == sum(bool(j) for v in table.values() for j in v.values()),
        "report count",
    )
    judge.decisions(table, doc["bounds"], band, rho)
    if state == "certified":
        judge.minimum(table, winner, band, rho, tol, doc["proof"])
    else:
        impossible(table, doc["proof"], band, rho, tol)


def route(plan, pair, stage, i, previous, packet):
    m, s = pair
    query = packet["request"]
    expected = [
        "nextpnr-ice40",
        "--up5k",
        "--package",
        "sg48",
        "--threads",
        "1",
        "--freq",
        "12",
        "--seed",
        s,
        "--pcf",
        "pins.pcf",
        "--json",
        "map.json",
        "--report",
        "timing.json",
        "--sdf",
        "route.sdf",
        "--write",
        "placed.json",
    ]
    check(
        key(query)
        == key(
            {
                "phase": stage,
                "index": i,
                "design": m,
                "seed": int(s),
                "map": plan["map"][m],
                "pins": plan["pins"],
                "previous": previous,
                "plan": key(plan),
                "argv": expected,
            }
        ),
        "different request",
    )
    marks = packet["hashes"]
    check(
        set(marks)
        == {
            "map.json",
            "pins.pcf",
            "timing.json",
            "placed.json",
            "route.sdf",
            "route.log",
        }
        and all(re.fullmatch("[0-9a-f]{64}", v) for v in marks.values()),
        "hash list",
    )
    check(
        query["map"] == marks["map.json"]
        and query["pins"] == marks["pins.pcf"]
        and marks["route.sdf"] == sha(packet["sdf"].encode("ascii")),
        "source identity",
    )
    paths, _ = graphs.unpack(packet["sdf"], packet["cells"])
    calls = graphs.certify(paths, packet["lines"])
    primary = graphs.printed(packet["timing"])
    check(
        primary == packet["nominal"] and sum(primary) == graphs.scalar(paths, F(1, 2)),
        "critical path",
    )
    info = json.loads(
        packet["timing"], parse_float=F, object_pairs_hook=judge.no_repeats
    )
    (freq,) = info["fmax"].values()
    check(
        freq["constraint"] == 12 and F(10**6) / freq["achieved"] == F(packet["period"]),
        "clock reading",
    )
    return calls


def replay(plan, first, late=None):
    rho = F(plan["policy"]["local"])
    tol = F(plan["policy"]["excess"])
    band = F(plan["policy"]["lo"]), F(plan["policy"]["hi"])
    labels = plan["order"]
    seeds = [str(s) for s in plan["seeds"]]
    check(
        len(set(labels)) == len(labels) >= 2
        and len(seeds) == len(set(seeds)) >= 1
        and set(labels) == set(plan["map"]),
        "declared grid",
    )
    check(0 < band[0] <= band[1] and 0 <= rho <= 1 and tol >= 0, "settings")
    table = {m: {s: [] for s in seeds} for m in labels}
    verification = 0
    initial = None
    for stage, block in [("select", first), ("audit", late)]:
        if block is None:
            break
        doc = block["summary"]
        history = doc["trace"]
        check(
            doc["plan"] == key(plan)
            and doc["phase"] == stage
            and doc["count"] == len(history) == len(block["jobs"]),
            "history declaration",
        )
        before = key(first["summary"]) if stage == "audit" else None
        check(doc["first"] == before, "first-stage lock")
        prev = before or key(plan)
        unseen = [[m, s] for m in labels for s in seeds if not table[m][s]]
        if stage == "audit":
            check(len(unseen) == len(history), "missing complement")
        for i, (entry, packet) in enumerate(zip(history, block["jobs"], strict=True)):
            state, _, ask, allowed = next_step(table, band, rho, tol)
            if stage == "audit":
                ask = unseen[i]
            else:
                check(
                    state == "continue" and ask is not None,
                    "continued past stopping time",
                )
            check(
                entry["query"] == ask and entry["allowed_before"] == allowed,
                "wrong adaptive step",
            )
            verification += route(plan, ask, stage, i + 1, prev, packet)
            m, s = ask
            check(not table[m][s], "duplicate")
            table[m][s] = packet["lines"]
            prev = key(packet)
            check(prev == entry["sha256"], "receipt chain")
        check(prev == doc["last"], "history tip")
        out = doc["outcome"]
        terminal(table, out, plan["policy"])
        if stage == "select":
            initial = out
        elif initial["choice"]:
            row = next(
                v for v in out["bounds"]["rows"] if v["design"] == initial["choice"]
            )
            check(F(row["excess"]) <= tol, "selected option fails")
        else:
            check(out["status"] == "impossible", "unsupported impossibility")
    return table, verification


def public(audit=False):
    data = judge.load(ROOT / "queue.json")
    ident = key(data)
    stages = []
    for name in ("first", "rest"):
        if name == "rest" and not audit:
            break
        doc = judge.load(ROOT / (name + ".json"))
        rows = graphs.read(name + ".json.z", doc["sha256"])
        check(
            doc["study"] == ident
            and doc["measurements"] == 0
            and set(rows) == set(data["plans"]),
            "public declaration",
        )
        check(doc["prior"] == (key(stages[0][0]) if stages else None), "missing link")
        check(
            doc["stage"] == ("audit" if stages else "select")
            and doc["jobs"] == sum(len(v["jobs"]) for v in rows.values()),
            "stage size",
        )
        check(doc["summaries"] == {k: v["summary"] for k, v in rows.items()}, "summary")
        stages.append((doc, rows))
    check(len(data["plans"]) == 10, "missing menu")
    calls = 0
    for task, plan in data["plans"].items():
        check(
            plan["task"] == task
            and plan["order"] == LABELS
            and list(map(str, plan["seeds"])) == SEEDS,
            "protocol grid",
        )
        check(
            plan["policy"]
            == {"lo": "4/5", "hi": "6/5", "local": "1/100", "excess": "0"},
            "fixed stress",
        )
        first = stages[0][1][task]
        late = stages[1][1][task] if audit else None
        table, amount = replay(plan, first, late)
        calls += amount
        v = first["summary"]["outcome"]
        print(
            task,
            v["status"],
            v["choice"],
            v["observed"],
            "minimum",
            v["proof"]["jobs"],
            "known",
            sum(bool(t) for row in table.values() for t in row.values()),
            flush=True,
        )
    print(
        "Independent scalar checks",
        calls,
        "evidence jobs",
        sum(rec[0]["jobs"] for rec in stages),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("--audit", action="store_true")
    args = cli.parse_args()
    public(args.audit)
