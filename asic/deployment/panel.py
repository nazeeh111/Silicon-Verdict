"""Select three comparisons from the published forecasts, before placement."""

import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
sys.path.insert(0, str(ROOT / "benchmark/unmapped"))
import acquire
import evidence
import issue
import judgment
from rewrite import FRAME, Program, encoded, hashfile, require, sha

PLAN = "21b4aed44aec96731701db28569831d500bae81497bfc0e031be7c2eac773ccb"
RECORDS = BASE / "records"
PANEL = RECORDS / "panel.json"
ARMS = ("ordinary", "compiler", "digits")
SIDES = ("base", "exchange")
TOOLS = ("ticks", "route_ps", "mapped_fs")
CONTROL = ("direct", "binary", "signed", "shared", "joint")
REFERENCES = CONTROL + ("skew", "analytic")
LANES = tuple(range(2, 14))


def role(a, b):
    return "first" if a < b else "second" if b < a else "tie"


def challenge(t, book, pred):
    mapped = pred["mapped_fs"]
    choice = min(CONTROL, key=lambda m: mapped[m])
    ratios = [Fraction(pred[k]["digits"], pred[k][choice]) for k in TOOLS]
    low, high = min(ratios), max(ratios)
    gap = high / low
    return {
        "task": t,
        "opponent": choice,
        "unique": book["digits"]["source"] != book[choice]["source"],
        "reversal": low < 1 < high,
        "range": [gap.numerator, gap.denominator],
        "ratios": [[x.numerator, x.denominator] for x in ratios],
    }


def allocate(frame, ledger, before):
    groups = judgment.population(frame)
    tasks = groups["sample"] + groups["stress"]
    graphs = ledger["programs"]
    forecasts = before["choices"]
    require(
        len(tasks) == len(set(tasks)) == 32
        and set(graphs) == set(forecasts) == set(tasks),
        "changed task set",
    )
    first = tasks[0]
    require(first == "k39x45", "reference order")
    candidates = {}
    for t in tasks:
        raw = graphs[t]
        require(set(raw) == set(judgment.METHODS), "incomplete method menu")
        if t == first:
            continue
        if all(raw["learned"]["source"] != raw[k]["source"] for k in REFERENCES):
            candidates[t] = frame["eligibility"][t]["choice"]["learned"]["estimate"]
    require(candidates, "no distinct compiler intervention")
    second = min(candidates, key=lambda t: (candidates[t], t))
    entries = [
        challenge(t, graphs[t], forecasts[t]["cost"])
        for t in tasks
        if t not in (first, second)
    ]
    match = [v for v in entries if v["unique"]]
    require(match, "no distinct model comparison")
    third = min(
        match, key=lambda v: (not v["reversal"], -Fraction(*v["range"]), v["task"])
    )
    selected = [
        (first, "learned", "analytic"),
        (second, "learned", "signed"),
        (third["task"], "digits", third["opponent"]),
    ]
    options = {}
    for name, (task, a, b) in zip(ARMS, selected, strict=True):
        programs = graphs[task]
        estimates = forecasts[task]["cost"]
        comparisons = {k: [estimates[k][m] for m in (a, b)] for k in TOOLS}
        if name != "digits":
            record = frame["eligibility"][task]["choice"]
            comparisons["learned_log_ppm"] = [
                record["learned"]["estimate"],
                record["analytic"]["estimate"] if name == "ordinary" else 0,
            ]
        require(programs[a]["source"] != programs[b]["source"], "identical source pair")
        options[name] = {
            "task": task,
            "coefficients": list(FRAME[task]),
            "sample": "ordinary" if task in frame["sample"] else "stress",
            "methods": [a, b],
            "sha256": [programs[k]["source"] for k in (a, b)],
            "cost": comparisons,
            "order": {k: role(*v) for k, v in comparisons.items()},
        }
    return {
        "arms": options,
        "compiler_qualifiers": candidates,
        "digit_candidates": entries,
        "digit_conflict": third["reversal"],
    }


def assignments(arms, side):
    require(side in SIDES, "assignment")
    out = {}
    for index, name in enumerate(ARMS):
        arm = arms[name]
        for i in range(4):
            lane = 2 + 4 * index + i
            pos = int((i in (1, 2)) != (side == "exchange"))
            out[lane] = {
                "arm": name,
                "task": arm["task"],
                "method": arm["methods"][pos],
                "xy": arm["coefficients"],
                "sha256": arm["sha256"][pos],
                "role": ("first", "second")[pos],
                "copy": 1 + (i >= 2),
            }
    require(tuple(out) == LANES, "lane census")
    return out


def programs(arms, ledger):
    pool = {}
    for name in ARMS:
        row = arms[name]
        t = row["task"]
        for m, h in zip(row["methods"], row["sha256"], strict=True):
            data = ledger["programs"][t][m]
            src = Program(*FRAME[t], data["ops"]).render()
            require(h == data["source"] == sha(src.encode()), "issued source mismatch")
            pool[t, m] = src
    require(
        len(pool) == len(set(pool.values())) == 6,
        "expected six independent source programs",
    )
    return pool


def sealed():
    require(
        hashfile(BASE / "plan.md") == PLAN and acquire.NEXT.exists(),
        "missing design plan or mapped forecasts",
    )
    frame, ledger = issue.verify()
    _, _, receipts, before = evidence.load(frame, ledger, ("prepare",))
    plan = allocate(frame, ledger, before)
    bindings = {
        side: {str(k): v for k, v in assignments(plan["arms"], side).items()}
        for side in SIDES
    }
    doc = {
        "schema": "sv-deployment-1",
        "evidence": "before_layout",
        "approved": False,
        "device_tested": False,
        "plan": PLAN,
        "inputs": {
            "issue": hashfile(issue.LOCK),
            "forecast": hashfile(acquire.NEXT),
            "receipt": receipts["prepare"]["receipt"],
        },
        "assignment": bindings,
        **plan,
    }
    return doc, programs(plan["arms"], ledger)


def check(write=False):
    doc, pool = sealed()
    if write:
        RECORDS.mkdir(parents=True, exist_ok=True)
        with PANEL.open("xb") as f:
            f.write(encoded(doc))
    require(PANEL.read_bytes() == encoded(doc), "wrong assignment")
    return doc, pool


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--issue", action="store_true")
    doc, src = check(p.parse_args().issue)
    print(hashfile(PANEL))
    print(json.dumps(doc["arms"], indent=2))
