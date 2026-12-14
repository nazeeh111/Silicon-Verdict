"""Bound selection, avoiding any access to follow-up tool outcomes."""

import argparse
import csv
import json
from fractions import Fraction

import generate as g
from generate import encoded, hashfile, issue, r, require, sha

CONTROLS = ("direct", "binary", "signed", "shared", "joint")
PARTNERS = tuple(k for k in CONTROLS if k != "signed")
SECONDARY = ("learned", "analytic", "digits", "skew", *PARTNERS)
HIST = g.TARGET / "conventional.json"
ISSUED = g.TARGET / "programs.json"
ITEMS = 44 * 9
INPUTS = (
    "generate.py",
    "control.py",
    "acquisition.py",
    "run.sh",
    "budget_metrics.py",
    "study.py",
    "test_budget.py",
)


def historic():
    require(hashfile(r.TRAINING) == r.FIT_DATA, "training data")
    rows = {}
    with r.TRAINING.open(newline="") as f:
        for row in csv.DictReader(f):
            t, m = row["task"], row["method"]
            if row["task_status"] != "qualified_model" or m not in CONTROLS:
                continue
            group = rows.setdefault(t, {})
            require(
                m not in group
                and row["fully_qualified"] == "1"
                and int(row["target_fs"])
                == max(int(row[s + "_tt"]) for s in ("left", "right"))
                and row["rtl"]
                == sha(r.project.Graph(*r.project.TASKS[t], m).render().encode()),
                "historical row",
            )
            group[m] = row
    require(
        len(rows) == 50
        and set(rows) == set(r.project.TASKS) - {"k27x31"}
        and all(set(x) == set(CONTROLS) for x in rows.values()),
        "baseline pool",
    )
    score = {}
    for choice in PARTNERS:
        losses = []
        for data in rows.values():
            win = min(("signed", choice), key=lambda m: int(data[m]["ideal"]))
            best = min(int(s["target_fs"]) for s in data.values())
            losses.append(Fraction(int(data[win]["target_fs"]) - best, best))
        score[choice] = sum(losses) / len(losses)
    order = sorted(PARTNERS, key=lambda k: (score[k], k))
    return {
        "protocol": g.PLAN,
        "file": r.FIT_DATA,
        "tasks": sorted(rows),
        "priority": order,
        "regret": {k: [v.numerator, v.denominator] for k, v in score.items()},
        "physical": False,
        "approved": False,
    }


def allocation(row, priority):
    require(
        set(row) == set(r.METHODS) and set(priority) == set(PARTNERS),
        "candidate universe",
    )
    first = row["signed"]["source"]
    choices = [m for m in priority if row[m]["source"] != first]
    require(choices, "no second conventional source")
    best = choices[0]
    result = {"conventional": {"second": best, "fallback": priority[0] != best}}
    for m in SECONDARY:
        same = row[m]["source"] == first
        result[m] = {"second": best if same else m, "fallback": same}
    require(
        all(row[v["second"]]["source"] != first for v in result.values()),
        "duplicate partner",
    )
    return result


def paths():
    return [
        *issue.FILES,
        r.HOME / "evidence.py",
        r.HOME / "responses.py",
        r.HOME / "recipe_guard.py",
        r.TRAINING,
        *(g.HERE / f for f in INPUTS),
        g.HERE / "plan.md",
        g.digits.SCHEDULE,
        g.digits.TRACE,
        HIST,
        g.TARGET / "control.json",
        g.TARGET / "generated.json",
        r.RESULT / "runtime.json",
        *(g.TARGET / b / "digits.json" for b in g.SLABS),
    ]


def freeze(exhaustive=False):
    old = historic()
    require(encoded(old) == HIST.read_bytes(), "conventional ranking")
    require(
        encoded(g.inspect(g.TARGET)) == (g.TARGET / "generated.json").read_bytes(),
        "changed generation",
    )
    earlier, parts = g.populations()
    programs = {}
    aliases = {}
    partners = {}
    for side, panel in parts.items():
        outputs = g.digits.verify(
            panel, json.loads((g.TARGET / side / "digits.json").read_bytes())
        )
        for (t, m), p in issue.programs(panel, outputs).items():
            if exhaustive:
                p.exhaustive()
            body = sha(p.render().encode())
            aliases.setdefault(body, []).append(t + "/" + m)
            programs.setdefault(t, {})[m] = {
                "source": body,
                "ops": [list(o) for o in p.ops],
                "adders": p.adders,
            }
    require(
        len(programs) == 88
        and all(len(v) == 9 for v in programs.values())
        and all(len({n.split("/")[0] for n in vs}) == 1 for vs in aliases.values())
        and set(programs).isdisjoint(r.tasks(earlier)),
        "wrong frame or cross-task alias",
    )
    for t, row in programs.items():
        partners[t] = allocation(row, old["priority"])
    return parts, {
        "schema": "sv-equal-mapping-1",
        "protocol": g.PLAN,
        "tool_inputs": {p.relative_to(g.ROOT).as_posix(): hashfile(p) for p in paths()},
        "cohorts": {s: v["sample"] for s, v in parts.items()},
        "generation": hashfile(g.TARGET / "generated.json"),
        "programs": programs,
        "duplicates": [a for a in aliases.values() if len(a) > 1],
        "strategies": partners,
        "method_order": list(r.METHODS),
        "physical": False,
        "approved": False,
    }


def verify(independent=False, create=False):
    frames, ledger = freeze(independent or create)
    if create:
        require(not ISSUED.exists(), "sealed")
        g.store(ISSUED, encoded(ledger))
    require(encoded(ledger) == ISSUED.read_bytes(), "source identity")
    return frames, ledger


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--conventional", action="store_true")
    p.add_argument("--issue", action="store_true")
    p.add_argument("--all-inputs", action="store_true")
    a = p.parse_args()
    if a.conventional:
        doc = historic()
        g.store(HIST, encoded(doc))
        print(
            hashfile(HIST),
            doc["priority"],
            {k: float(Fraction(*v)) for k, v in doc["regret"].items()},
        )
    else:
        verify(a.all_inputs, a.issue)
        print("SOURCES", hashfile(ISSUED))
