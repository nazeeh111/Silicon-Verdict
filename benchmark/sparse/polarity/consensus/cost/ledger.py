"""Charge ordered comparisons using mapped identity, preserving all 37 ballots."""

import csv
import hashlib
from fractions import Fraction as Q
from itertools import combinations
from pathlib import Path

from ....program import need

HERE = Path(__file__).resolve().parent
HOME = HERE.parent
PLAN = "ab83db4f5d0215b0df823ed0182d884366c91714"
PIN = "c7371b72fb9c19c528f8e7bdc3ccb845a0e6dd49"
INPUTS = {
    "cost/plan.md": "cb8713e5e3d15ca7dc3af4266a935e119e74f4697a2bce8c4f7be5762a30ec00",
    "pairs.csv": "8c1bc8788d492c9520aecbfa847bb437c35423e89bd19f2e3ed2562278db10a1",
    "records/comparisons.csv": "9662662e5a93ae60b9687956f8ea330475899fcf916b4260c335f908635e6713",
    "records/timing.csv": "99e2a089d3700fd93fcdd8bcc0f9c6ec380ba8e5328bf3760c4a1718b29b2fde",
}
OUT = HERE / "report.json"
ORDERS = ("scenarios", "margin", "simulation", "reference")
CAP = 25000
SETTINGS = (0, 1000, 2000, 5000, 10000, CAP)
TIMES = tuple(f"{c}_{d}_fs" for c in ("tt", "ss", "ff") for d in ("left", "right"))


def rows(name):
    raw = (HOME / name).read_bytes()
    need(hashlib.sha256(raw).hexdigest() == INPUTS[name], "changed " + name)
    return list(csv.DictReader(raw.decode("ascii").splitlines()))


def read():
    need(
        hashlib.sha256((HERE / "plan.md").read_bytes()).hexdigest()
        == INPUTS["cost/plan.md"],
        "different scoring plan",
    )
    tables = {}
    for row in rows("records/timing.csv"):
        task = row["task"]
        job = row["job"]
        key = job.removeprefix(task + "-")
        t = tables.setdefault(task, {})
        need(
            key not in t and job == task + "-" + key and not row["issues"],
            "bad input row",
        )
        times = (int(row["mapped_fs"]), *(int(row[c]) for c in TIMES))
        need(min(times) > 0, "missing period")
        t[key] = (row["map"], times)
    need(
        len(tables) == 37 and all(len(t) == 10 for t in tables.values()),
        "timing census",
    )
    periods = {}
    ranked = {}
    for task, t in tables.items():
        aliases = {}
        for m, times in t.values():
            need(aliases.setdefault(m, times) == times, "conflicting use of map")
        periods[task] = {m: max(vals[1:3]) for m, vals in aliases.items()}
        ranked[task] = {s: [None] * 3 for s in ORDERS}
    universe = {(k, a, b) for k, t in tables.items() for a, b in combinations(t, 2)}
    for frozen, final in zip(
        rows("pairs.csv"), rows("records/comparisons.csv"), strict=True
    ):
        k, a, b = (frozen[n] for n in ("task", "first", "second"))
        need(
            (k, a, b) in universe
            and all(
                frozen[n] == final[n] for n in ("task", "first", "second", *ORDERS)
            ),
            "pair or rank drift",
        )
        universe.remove((k, a, b))
        m, first = tables[k][a]
        n, second = tables[k][b]
        x = first[0] - second[0]
        y = periods[k][m] - periods[k][n]
        need(
            x == int(final["delta_mapped_fs"])
            and abs(x) == int(frozen["margin_fs"])
            and y == int(final["delta_typical_fs"])
            and int(x * y < 0) == int(final["reversal"]),
            "recorded gaps",
        )
        for s in ORDERS:
            rank = int(frozen[s])
            if rank:
                need(
                    x and 1 <= rank <= 3 and ranked[k][s][rank - 1] is None,
                    "invalid nomination",
                )
                ranked[k][s][rank - 1] = ((a, b), (m, n) if x < 0 else (n, m))
    need(
        not universe and all(all(v) for r in ranked.values() for v in r.values()),
        "missing nomination",
    )
    return periods, ranked


def exclusive(rank):
    """Cancel only common *source* pairs before relaxing the dependencies."""
    result = []
    for name, other in (("scenarios", "margin"), ("margin", "scenarios")):
        seen = {pair for pair, _ in rank[other]}
        result.append([edge for pair, edge in rank[name] if pair not in seen])
    return tuple(result)


def charge(values, ordered, budget):
    used = set()
    hits = []
    for _, (u, v) in ordered:
        if len(used | {u, v}) <= budget:
            used.update([u, v])
            hits.append(max(0, values[u] - values[v]))
    return len(used), hits


def metrics(periods, ranked):
    panels = {}
    contributions = {k: 0 for k in periods}
    for b in range(2, 7):
        panels[str(b)] = {}
        for method in ORDERS:
            used = 0
            costs = []
            for k, y in periods.items():
                n, hits = charge(y, ranked[k][method], b)
                used += n
                costs.extend(hits)
                if b == 6 and method in ("scenarios", "margin"):
                    contributions[k] += sum(hits) * (1 if method == "scenarios" else -1)
            peak = max(costs)
            panels[str(b)][method] = {
                "maps": used,
                "layouts": 2 * used,
                "pairs": len(costs),
                "positive": sum(v > 0 for v in costs),
                "total": sum(costs),
                "mean": str(Q(sum(costs), len(costs))),
                "largest": peak,
                "without_largest": sum(costs) - peak,
            }
    return {
        "budget": panels,
        "by_task": contributions,
        "omit_family": {
            str(i): sum(
                value for key, value in contributions.items() if key[1] != str(i)
            )
            for i in range(8)
        },
    }


def limits(positive, negative, values, r):
    """Upper endpoint if every use can move independently."""
    return sum(max(0, values[u] - values[v] + 2 * r) for u, v in positive) - sum(
        max(0, values[u] - values[v] - 2 * r) for u, v in negative
    )


def metadata():
    return {
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "analysis": "retrospective",
        "plan": PLAN,
        "source": PIN,
        "inputs": INPUTS,
        "unit": "fs",
        "cap": CAP,
    }
