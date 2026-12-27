"""Challenge the permanent-offset results in the original input coordinates."""

import hashlib
import json
import subprocess
from fractions import Fraction as Q

from ...program import need
from . import cases
from .smt import atom


def maximum(name, expressions):
    return [
        f"(declare-const {name} Real)",
        *(f"(assert (>= {name} {x}))" for x in expressions),
        "(assert (or " + " ".join(f"(= {name} {x})" for x in expressions) + "))",
    ]


def checks(table, report):
    methods = report["methods"]
    header = ["(reset)", "(set-logic QF_LRA)", "(declare-const R Real)"]
    for j in range(len(methods)):
        header += [
            f"(declare-const Z{j} Real)",
            f"(assert (and (>= Z{j} (- R)) (<= Z{j} R)))",
        ]
    totals = []
    for i, (times, a, b, _) in enumerate(table.values()):
        for name, letter in ((a, "A"), (b, "B")):
            u = methods.index(name.split("-", 1)[1])
            candidates = []
            for key, periods in times.items():
                j = methods.index(key.split("-", 1)[1])
                # Z is shared by every task and every corner of one method.
                # Hand every corner comparison directly to the external solver.
                for base, other in zip(times[name], periods, strict=True):
                    candidates.append(f"(- (+ {base} Z{u}) (+ {other} Z{j}))")
            header.extend(maximum(letter + str(i), candidates))
        totals.append(f"(- A{i} B{i})")
    header.append("(define-fun net () Real (+ 0 " + " ".join(totals) + "))")
    expected = []

    def append(constraint, status):
        header.extend(["(push)", f"(assert {constraint})", "(check-sat)", "(pop)"])
        expected.append(status)

    for radius, (low, high) in report["bounds_fs"].items():
        for sign, target, status in (
            ("<", low, "unsat"),
            ("=", low, "sat"),
            (">", high, "unsat"),
            ("=", high, "sat"),
        ):
            append(
                f"(and (= R {atom(Q(radius))}) ({sign} net {atom(Q(target))}))", status
            )
    root = Q(report["tie_radius_fs"])
    append(f"(and (= R {atom(root)}) (= net 0))", "sat")
    append(f"(and (>= R 0) (< R {atom(root)}) (= net 0))", "unsat")
    return "\n".join(header) + "\n", expected


def challenge():
    results = json.loads((cases.ROOT / "permanent.json").read_bytes())
    count = 0
    jobs = {}
    for group, methods in cases.load().items():
        for policy, tasks in methods.items():
            if not tasks:
                continue
            job, expected = checks(tasks, results["cohorts"][group][policy])
            if job in jobs:
                need(expected == jobs[job], "duplicated scenario")
                continue
            jobs[job] = expected
            p = subprocess.run(
                ["z3", "-in", "-smt2"],
                input=job.encode("ascii"),
                capture_output=True,
                timeout=300,
                check=True,
            )
            result = p.stdout.decode("ascii").splitlines()
            need(
                result == expected,
                "incorrect bound or first tie " + str((group, policy, result)),
            )
            count += len(result)
            print(group, policy, len(result), "verified", flush=True)
    print(subprocess.check_output(["z3", "-version"], text=True).strip())
    print(
        len(jobs),
        "distinct comparison problems,",
        count,
        "queries.",
        hashlib.sha256("".join(jobs).encode("ascii")).hexdigest(),
    )


if __name__ == "__main__":
    challenge()
