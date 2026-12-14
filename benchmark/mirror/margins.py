"""Query costs for jointly identifying an optimum and deciding its stability."""

import argparse
from collections import Counter
from itertools import combinations
from pathlib import Path

import budget
import checker
from budget import require
from programs import DATA, encoded, hashfile

RADII_PS = (0, 1, 5, 10, 25, 50, 100)
STUDY = "margins.json"


def ready(left, revealed, e):
    """Return the status forced by the observed calls, or None if ambiguous."""
    require(
        type(e) is int and e >= 0 and left.keys() >= revealed.keys(),
        "error radius or keys",
    )
    require(
        all(
            type(x) is int and x > 0
            for table in (left, revealed)
            for x in table.values()
        ),
        "period",
    )
    if not revealed:
        return None
    scores = {k: max(left[k], r) for k, r in revealed.items()}
    v = min(scores.values())
    unknown = [x for k, x in left.items() if k not in scores]
    if any(x < v for x in unknown):
        return None
    cutoff = v + 2 * e
    if sum(x <= cutoff for x in scores.values()) > 1:
        return False
    if any(x <= cutoff for x in unknown):
        return None
    return True


def ask(left, get, order, e):
    queried = {}

    def read(k):
        require(k not in queried, "duplicate")
        queried[k] = get(k)
        return queried[k]

    start = budget.visit(left, read, order, len(left))
    info = start["certificate"]
    require(info["certified"], "missing optimum")
    limit = info["upper_fs"] + 2 * e
    for k in order:
        if ready(left, queried, e) is not None:
            break
        if k not in queried and left[k] <= limit:
            read(k)
    result = ready(left, queried, e)
    require(result is not None, "incomplete decision")
    return {"queries": list(queried), "nominal": start["completed"], "robust": result}


def exact(left, right, e):
    budget.validate(left, list(right))
    budget.validate(right, list(left))
    costs = {k: max(left[k], r) for k, r in right.items()}
    v = min(costs.values())
    h = v + 2 * e
    mandatory = {m for m, x in left.items() if x < v}
    close = {m for m, x in costs.items() if x <= h}
    add = int(all(costs[m] != v for m in mandatory))
    core = len(mandatory) + add
    robust = len(close) == 1
    joint = (
        sum(x <= h for x in left.values())
        if robust
        else core + max(0, 2 - len(mandatory & close) - add)
    )
    return core, joint, robust


def enumerate_min(left, right, e):
    """Complete omitted labels twice. Maximum ambiguity is achieved at both extremes."""
    v = sorted(max(left[k], right[k]) for k in left)
    cutoff = v[0] + 2 * e
    expected = v[1] > cutoff
    core = joint = None
    proved = 0
    for n in range(1, len(left) + 1):
        for k in combinations(left, n):
            lower = {m: max(x, right[m] if m in k else 1) for m, x in left.items()}
            upper = {
                m: max(x, right[m] if m in k else cutoff + 1) for m, x in left.items()
            }
            tested = min(lower[m] for m in k)
            nominal = min(lower.values()) == tested
            passes = nominal and (sorted(lower.values())[1] > cutoff) == (
                sorted(upper.values())[1] > cutoff
            )
            if nominal and core is None:
                core = n
            if passes:
                proved += 1
                if joint is None:
                    joint = n
            actual = ready(left, {m: right[m] for m in k}, e)
            require(
                (actual is not None) == passes and (not passes or actual is expected),
                "extreme completions",
            )
    return core, joint, expected, proved


def frame():
    paired = checker.rows("placements")
    allowed = set(checker.doc("sensitivity")["complete"])
    scope = checker.doc("adaptive")["groups"]
    require(
        len(allowed) == 50
        and {k for k, r in scope.items() if r["unavailable"] is None} == allowed,
        "census",
    )
    data = {task: {} for task in sorted(allowed)}
    for row in paired:
        t, m = row["task"], row["method"]
        if t not in allowed:
            continue
        require(
            row["task_status"] == "qualified_model" and m not in data[t], "eligibility"
        )
        data[t][m] = tuple(int(row[a + "_tt"]) for a in ("left", "right"))
    require(all(tuple(row) == checker.LABELS for row in data.values()), "group labels")
    return data, scope


def study():
    tasks, executed = frame()
    priorities = checker.doc("before-right")["decisions"]
    details = {}
    totals = {}
    for ps in RADII_PS:
        e = ps * 1000
        counts = Counter()
        rows = {}
        for t, periods in tasks.items():
            left = {m: v[0] for m, v in periods.items()}
            right = {m: v[1] for m, v in periods.items()}
            answer = exact(left, right, e)
            enumerated = enumerate_min(left, right, e)
            require(answer == enumerated[:3], "minimum counts")
            nominal, cost, verdict = answer
            row = {
                "nominal_min": nominal,
                "joint_min": cost,
                "robust": verdict,
                "proof_sets": enumerated[3],
            }
            counts.update(
                {
                    "positive": int(verdict),
                    "negative": int(not verdict),
                    "minimum": cost,
                    "nominal_minimum": nominal,
                }
            )
            for policy in ("baseline", "learned"):
                plan = ask(left, right.__getitem__, priorities[t][policy], e)
                require(
                    plan["nominal"] == executed[t][policy]["completed"]
                    and plan["robust"] == verdict
                    and len(plan["queries"]) >= cost,
                    "acute decision drift",
                )
                counts[policy] += len(plan["queries"])
                counts[policy + "_nominal"] += len(plan["nominal"])
                counts[policy + "_settled_early"] += int(
                    plan["nominal"] == plan["queries"]
                )
                counts[policy + "_attained"] += int(len(plan["queries"]) == cost)
                row[policy] = plan["queries"]
            rows[t] = row
        details[str(ps)] = rows
        totals[str(ps)] = dict(counts)
        print(ps, "ps", totals[str(ps)])
    return {
        "schema": "mirror-stability-1",
        "sensitivity_only": True,
        "router_jobs_added": 0,
        "post_outcome": True,
        "evidence": "secondary_asic_model",
        "device_tested": False,
        "source": hashfile(DATA / "sensitivity.json"),
        "plan": hashfile(checker.BASE / "margin.md"),
        "radius_ps": totals,
        "records": details,
    }


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--out", type=Path)
    opt = arg.parse_args()
    document = encoded(study())
    if opt.out:
        with opt.out.open("xb") as f:
            f.write(document)
    else:
        require((DATA / STUDY).read_bytes() == document, "different margin result")
