"""Test every subset by monotone elimination on a finite menu of timing probes."""

import argparse
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

from firmware.fourway import POSITIONS

from ..model import require, sha
from . import raw

CORNERS = ("ff", "tt", "ss")
MINIMA = {"relaxed": -49999, "nominal": 1, "robust": 50001}
GUARD = 50001
HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "estimates" / "suites.json"
PLAN = "cd101107f7e31ce7b69e287a255cc2195007f3b4"


def problem(target, grid, views, full):
    """Build equations with explicit columns for every copy and method."""
    tags = sorted(grid)
    columns = []
    margins = []
    controls = []

    def col(values):
        columns.append(tuple(values))
        return len(columns) - 1

    for view in views:
        for m in raw.MODES:
            current = target[m]["static"][view]
            values = current["worst_fs"]
            role = POSITIONS[m]
            prefix = f"{view}/{m}/"
            times = [grid[t][m, view] for t in tags]
            methods = {}
            for i, method in enumerate(raw.NAMES):
                lanes = [j for j, k in enumerate(role) if k == i]
                require(len(lanes) == 2, "two copies")
                methods[method] = col(max(v[j] for j in lanes) for v in times)
            order = sorted(values, key=values.get)
            require(
                set(order) == set(methods) and len(set(values.values())) == 4,
                "strict target",
            )
            for a, b in combinations(order, 2):
                if full or a == order[0]:
                    margins.append((methods[a], methods[b], prefix + a + "<" + b))
            ceiling = col([current["ceiling_fs"]] * len(tags))
            for i in range(8):
                controls.append(
                    (ceiling, col(v[i] for v in times), prefix + f"control<{i + 6}")
                )

    # Identical rows have identical consequences in every inequality. Keep
    # a reverse map to expand each deletion and the greatest solution.
    groups = {}
    for j, profile in enumerate(zip(*columns, strict=True)):
        groups.setdefault(profile, []).append(j)
    ids = tuple(tuple(g) for g in groups.values())
    return tags, ids, tuple(groups), margins, controls


def limits(rows, active, tests):
    cols = {j for a, b, *_ in tests for j in (a, b)}
    return {j: max(rows[i][j] for i in active) for j in cols}


def slack(rows, active, tests):
    hi = limits(rows, active, tests)
    return min(hi[b] - hi[a] for a, b, _ in tests)


def ok(rows, active, rules):
    if not active:
        return False
    hi = limits(rows, active, rules)
    return all(hi[b] - hi[a] >= required for a, b, _, required in rules)


def peel(rows, rules):
    active = list(range(len(rows)))
    history = []
    while active:
        hi = limits(rows, active, rules)
        removed = {}
        for i in active:
            for a, b, name, minimum in rules:
                if rows[i][a] + minimum > hi[b]:
                    removed[i] = name
                    break
        if not removed:
            break
        active = [i for i in active if i not in removed]
        history.append(removed)
    require(not active or ok(rows, active, rules), "invalid fixed point")
    return active, history


def constraints(margins, controls, minimum):
    return [(*r, minimum) for r in margins] + [(*r, GUARD) for r in controls]


def best(rows, margins, controls):
    all_rows = range(len(rows))
    if controls and slack(rows, all_rows, controls) < GUARD:
        return None
    # Sufficient lower bound is attained by keeping the whole population.
    lo = slack(rows, all_rows, margins)
    hi = 1 + min(
        max(v[b] for v in rows) - min(v[a] for v in rows) for a, b, _ in margins
    )
    while hi - lo > 1:
        mid = (hi + lo) // 2
        viable, _ = peel(rows, constraints(margins, controls, mid))
        if viable:
            lo = mid
        else:
            hi = mid
    return lo


def compact(rows, active, rules):
    # Preserve the maximum on each required right hand side. LHS can only
    # decrease after removing probes. Further removals are optional.
    chosen = sorted(
        {max(active, key=lambda i: rows[i][j]) for j in {b for _, b, *_ in rules}}
    )
    require(ok(rows, chosen, rules), "lost an extremum")
    for k in chosen[::-1]:
        trial = [i for i in chosen if i != k]
        if ok(rows, trial, rules):
            chosen = trial
    return chosen


def solve(problem, guarded):
    tags, groups, rows, comparisons, guards = problem
    controls = guards if guarded else []
    peak = best(rows, comparisons, controls)
    requests = dict(MINIMA)
    if peak is not None:
        requests.update(maximum=peak, above_maximum=peak + 1)
    result = {
        "profiles": len(rows),
        "comparisons": len(comparisons),
        "guard_tests": len(controls),
        "max_lead_fs": peak,
        "trials": {},
        "control_failures": [
            name
            for a, b, name in guards
            if max(r[b] for r in rows) - rows[0][a] < GUARD
        ],
    }

    def members(items):
        return sorted(j for i in items for j in groups[i])

    for kind, minimum in requests.items():
        rules = constraints(comparisons, controls, minimum)
        active, history = peel(rows, rules)
        require(
            bool(active) == (peak is not None and peak >= minimum), "incorrect lead"
        )
        row = {
            "minimum_fs": minimum,
            "count": len(members(active)),
            "rounds": [
                {
                    "deleted": members(step),
                    "first_violation": dict(
                        Counter(name for i, name in step.items() for _ in groups[i])
                    ),
                }
                for step in history
            ],
        }
        if active:
            take = compact(rows, active, rules)
            row["witness"] = [tags[groups[i][0]] for i in take]
            row["witness_lead_fs"] = slack(rows, take, comparisons)
            row["witness_control_fs"] = slack(rows, take, guards)
        result["trials"][kind] = row
    return result


def compute():
    target, data = raw.grid()
    jobs = {}
    for group in ("all", *CORNERS):
        for full in (False, True):
            family = "order" if full else "leaders"
            inst = problem(target, data, CORNERS if group == "all" else [group], full)
            for gated in (False, True):
                case = "screened" if gated else "plain"
                jobs[f"{group}/{family}/{case}"] = solve(inst, gated)
    return {
        "schema": "sv-probe-suites-1",
        "evidence": "conditional_asic_simulation",
        "physical": False,
        "approved": False,
        "plan_commit": PLAN,
        "plan_sha256": sha(HERE / "suite-plan.md"),
        "source_rows_sha256": sha(HERE / "estimates/probes.csv"),
        "index": sorted(data),
        "results": jobs,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    record = compute()
    raw_bytes = (
        json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    if args.record:
        with OUTPUT.open("xb") as stream:
            stream.write(raw_bytes)
    require(OUTPUT.read_bytes() == raw_bytes, "suite replay")
    for scope, result in record["results"].items():
        print(
            scope,
            result["max_lead_fs"],
            "fs",
            len(result["control_failures"]),
            "blocked copies",
            [t["count"] for t in result["trials"].values()],
        )
    print("Verified", len(record["results"]), "suite questions", sha(OUTPUT))


if __name__ == "__main__":
    main()
