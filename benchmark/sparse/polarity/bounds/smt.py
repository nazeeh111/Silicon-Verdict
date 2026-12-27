"""Optional external cross-check with Z3 over exact linear real arithmetic.

No optimizer calls or path lemmas appear in the solver input. Describe each
loss by its original collection of inequalities plus an attained equality.
"""

import argparse
import hashlib
import random
import subprocess
from fractions import Fraction as Q

from . import cases, check, model


def atom(x):
    q = Q(x)
    n = str(abs(q.numerator))
    if q.denominator != 1:
        n = f"(/ {n} {q.denominator})"
    return f"(- {n})" if x < 0 else n


def problem(times, labels, a, b, box, lower, upper):
    names = {key: f"X{i}" for i, key in enumerate(box)}
    code = ["(reset)", "(set-logic QF_LRA)"]
    for key, (l, h) in box.items():
        z = names[key]
        code += [
            f"(declare-const {z} Real)",
            f"(assert (and (<= {atom(l)} {z}) (<= {z} {atom(h)})))",
        ]
    for j, r in ((a, "RA"), (b, "RB")):
        code.append(f"(declare-const {r} Real)")
        eq = []
        for k in times:
            for i, ti in enumerate(times[j]):
                lhs = f"(+ {ti} {names[labels[j][i]]})"
                rhs = f"(+ {times[k][i]} {names[labels[k][i]]})"
                diff = f"(- {lhs} {rhs})"
                code.append(f"(assert (>= {r} {diff}))")
                eq.append(f"(= {r} {diff})")
        code.append("(assert (or " + " ".join(eq) + "))")
    for rel, value in (("<", lower), ("=", lower), (">", upper), ("=", upper)):
        code += [
            "(push)",
            f"(assert ({rel} (- RA RB) {atom(value)}))",
            "(check-sat)",
            "(pop)",
        ]
    return "\n".join(code) + "\n"


def challenges():
    t = {"a": [12, 12], "b": [3, 4], "k": [2, 2]}
    g = {"a": [0, 1], "b": [1, 0], "k": [0, 1]}
    yield t, g, "a", "b", {0: (0, 0), 1: (0, 1)}
    rng = random.Random(991784)
    for _ in range(96):
        n, m = rng.randrange(2, 7), rng.randrange(1, 7)
        v = rng.randrange(1, 9)
        timing = {j: [rng.randint(20, 48) for _ in range(m)] for j in range(n)}
        groups = {j: [rng.randrange(v) for _ in range(m)] for j in timing}
        limits = {
            k: (
                Q(rng.randint(-6, 0), rng.randint(1, 4)),
                Q(rng.randint(0, 9), rng.randint(1, 5)),
            )
            for k in sorted({u for row in groups.values() for u in row})
        }
        yield timing, groups, 0, 1, limits


def observations():
    # Independent reconstruction of the alternating channel labels.
    for members in cases.load()["combined"].values():
        for t, a, b, _ in members.values():
            for r in (5000, 10000, 25000):
                labels = {
                    j: [(index % 2) ^ (s % 2) for s in range(6)]
                    for index, j in enumerate(t)
                }
                yield t, labels, a, b, {0: (-r, r), 1: (-r, r)}
            yield (
                t,
                model.independent(t),
                a,
                b,
                {(j, c): (-10000, 10000) for j in t for c in range(6)},
            )


def exercise(with_study=True):
    code = []
    synthetic = list(challenges())
    stored = list(observations()) if with_study else []
    for t, g, a, b, box in synthetic + stored:
        lo = -check.verify(t, g, b, a, box, model.upper(t, g, b, a, box))
        hi = check.verify(t, g, a, b, box, model.upper(t, g, a, b, box))
        code.append(problem(t, g, a, b, box, lo, hi))
    raw = "".join(code).encode("ascii")
    cmd = ["z3", "-in", "-smt2"]
    p = subprocess.run(cmd, input=raw, capture_output=True, timeout=240, check=True)
    actual = p.stdout.decode("ascii").splitlines()
    expected = ["unsat", "sat", "unsat", "sat"] * len(code)
    if actual != expected:
        where = next(
            (i for i, x in enumerate(actual) if i >= len(expected) or x != expected[i]),
            len(actual),
        )
        raise ValueError(f"solver disagreement, query {where}, case {where // 4}")
    print(subprocess.check_output(["z3", "-version"], text=True).strip())
    print(
        len(synthetic),
        "test tables,",
        len(stored),
        "study scenarios,",
        len(actual),
        "checked satisfiability queries.",
    )
    print("SMT-LIB SHA-256", hashlib.sha256(raw).hexdigest())
    return len(actual)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic-only", action="store_true")
    exercise(not parser.parse_args().synthetic_only)
