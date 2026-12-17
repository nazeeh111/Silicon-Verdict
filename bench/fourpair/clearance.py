"""Supplementary tradeoff between recovered rankings and control clearance."""

import argparse
import json

from ..model import require, sha
from . import certificate, raw, suites

OUT = raw.HOME / "clearance.json"


def path(rows, comparisons, guards):
    """Every attainable non-dominated pair of minimum gaps and a witness."""
    active = list(range(len(rows)))
    solutions = []
    while active:
        lead = suites.slack(rows, active, comparisons)
        gap = suites.slack(rows, active, guards)
        if solutions:
            require(
                lead > solutions[-1][0] and gap <= solutions[-1][1], "nonmonotone trace"
            )
        solutions.append((lead, gap, active))
        # Until the current lead is exceeded, this same largest set maximizes
        # every copy's clearance. Integer fs suffice for the next step.
        active, _ = suites.peel(rows, suites.constraints(comparisons, [], lead + 1))
    return solutions


def quantify(problem, target, signal, whole):
    tags, groups, rows, criteria, guards = problem
    history = path(rows, criteria, guards)
    pairs, controls = certificate.tests(target, suites.CORNERS, whole)
    profiles = [signal[tags[g[0]]] for g in groups]

    def crosscheck(bound):
        rule = certificate.encoding(profiles, pairs, controls, bound, False)
        return list(certificate.indexes(certificate.close(rule, len(profiles))))

    active = list(range(len(rows)))
    for lead, gap, selected in history:
        require(active == selected == crosscheck(lead), "different admissible set")
        active = crosscheck(lead + 1)
        alternate = min(
            max(profiles[i][key] for i in selected) - v for key, v in controls.items()
        )
        require(gap == alternate, "different reference estimate")
    require(not active, "missing solution")
    curve = []
    for j, (lead, gap, selected) in enumerate(history):
        if j + 1 < len(history) and history[j + 1][1] == gap:
            continue
        rules = [(*row, lead) for row in criteria] + [(*row, gap) for row in guards]
        witness = suites.compact(rows, selected, rules)
        curve.append(
            {
                "order_gap_fs": lead,
                "control_gap_fs": gap,
                "suite": [tags[groups[i][0]] for i in witness],
                "greatest_population": sum(len(groups[i]) for i in selected),
            }
        )
    budgets = {}
    for kind, demand in [
        ("whole_menu", history[0][0]),
        ("nominal", 1),
        ("robust", 50001),
        ("optimal", history[-1][0]),
    ]:
        match = next((entry for entry in history if entry[0] >= demand), None)
        if match is None:
            budgets[kind] = None
            continue
        lead, gap, selected = match
        detail = {}
        for i, j, key in guards:
            at = max(selected, key=lambda h: rows[h][j])
            headroom = rows[at][j] - rows[at][i]
            if headroom <= 50000:
                detail[key] = {
                    "control_fs": rows[at][i],
                    "maximum_fs": rows[at][j],
                    "gap_fs": headroom,
                    "required_reduction_fs": 50001 - headroom,
                    "witness": tags[groups[at][0]],
                }
        uniform = max([0] + [r["required_reduction_fs"] for r in detail.values()])
        require(uniform == max(0, 50001 - gap), "uniform reduction")
        budgets[kind] = {
            "minimum_required_lead_fs": demand,
            "attained_lead_fs": lead,
            "best_control_gap_fs": gap,
            "uniform_reduction_fs": uniform,
            "limiting_copies": detail,
        }
    return {
        "all_steps": len(history),
        "best_joint_gap_fs": max(min(row[0], row[1]) for row in history),
        "frontier": curve,
        "budgets": budgets,
    }


def compute():
    target, grid = raw.grid()
    independent, signal = certificate.inputs()
    require(independent == target and set(signal) == set(grid), "input identity")
    return {
        "schema": "sv-four-clearance-1",
        "physical": False,
        "approved": False,
        "evidence": "conditional_asic_simulation",
        "analysis": "supplementary",
        "suite_sha256": sha(suites.OUTPUT),
        "jobs": {
            question: quantify(
                suites.problem(target, grid, suites.CORNERS, whole),
                target,
                signal,
                whole,
            )
            for question, whole in (("leaders", False), ("order", True))
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    opts = parser.parse_args()
    report = compute()
    content = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()
    if opts.record:
        with OUT.open("xb") as stream:
            stream.write(content)
    require(OUT.read_bytes() == content, "different clearance frontier")
    for key, d in report["jobs"].items():
        print(
            key,
            d["all_steps"],
            "steps",
            len(d["frontier"]),
            "points",
            d["best_joint_gap_fs"],
            "fs joint",
        )
        for name, q in d["budgets"].items():
            if q:
                print(
                    name,
                    "uniform reduction",
                    q["uniform_reduction_fs"],
                    "fs. Limiting copies",
                    len(q["limiting_copies"]),
                )
    print("Verified the conditional control budget", sha(OUT))


if __name__ == "__main__":
    main()
