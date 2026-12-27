"""Look for a real-valued box perturbation that violates either reported bound."""

import json
import subprocess
from fractions import Fraction as Q
from itertools import pairwise

from ....program import need
from . import check, cuts


def real(v):
    f = Q(v)
    if f < 0:
        return f"(- {real(-f)})"
    if f.denominator == 1:
        return str(f.numerator)
    return f"(/ {f.numerator} {f.denominator})"


def violated(line, relation):
    terms = []
    for (a, b), (x, y) in pairwise(line):
        slope = (y - b) / (x - a)
        bound = f"(+ {real(b - slope * a)} (* {real(slope)} r))"
        terms.append(
            f"(and (<= {real(a)} r) (<= r {real(x)}) ({relation} score {bound}))"
        )
    return "(or " + " ".join(terms) + ")"


def probe(v, edges, curves):
    names = {k: "y" + str(i) for i, k in enumerate(sorted(v))}
    lines = [
        "(push 1)",
        "(declare-const r Real)",
        f"(assert (and (<= 0 r) (<= r {check.LIMIT})))",
    ]
    for k, x in names.items():
        val = real(v[k])
        lines.extend(
            [
                f"(declare-const {x} Real)",
                f"(assert (and (<= (- {val} r) {x}) (<= {x} (+ {val} r))))",
            ]
        )

    def hinge(group):
        if not group:
            return "0"
        rows = []
        for i, j in group:
            x, y = names[i], names[j]
            rows.append(f"(ite (> {x} {y}) (- {x} {y}) 0)")
        return rows[0] if len(rows) == 1 else "(+ " + " ".join(rows) + ")"

    lines.append(f"(define-fun score () Real (- {hinge(edges[0])} {hinge(edges[1])}))")
    for k, rel in (("lower", "<"), ("upper", ">")):
        expr = violated(cuts.parse(curves[k], check.LIMIT), rel)
        lines.extend(["(push 1)", f"(assert {expr})", "(check-sat)", "(pop 1)"])
    return lines + ["(pop 1)"]


def challenge(data):
    y, groups = check.tables(data)
    script = ["(set-logic QF_LRA)"]
    for k in sorted(y):
        p, n = check.difference(groups[k])
        script.extend(probe(y[k], (p, n), data["curves"][k]))
    replies = subprocess.run(
        ["z3", "-in"],
        input="\n".join(script) + "\n",
        text=True,
        capture_output=True,
        check=True,
        timeout=240,
    )
    need(
        replies.stdout.split() == ["unsat"] * (2 * len(y)) and not replies.stderr,
        "solver found a violation or did not decide",
    )
    return len(y) * 2


if __name__ == "__main__":
    d = json.loads((check.BASE / "report.json").read_bytes())
    print(challenge(d), "real counterexample queries unsatisfiable")
