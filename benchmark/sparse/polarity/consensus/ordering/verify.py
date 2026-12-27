"""Check all score witnesses. Optionally ask Z3 whether *any* score starts earlier.

This module reads the measured comparator rows directly. It imports neither
the order solver nor the fit, the search policy or the scoring modules.
"""

import argparse
import csv
import hashlib
import json
import subprocess
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODES = ("routed", "separate", "persistent")
CAP = 100000  # quarter fs
SHA = "3fd1cf366d2b574ef24098ab658b03069a5df146cd392eb92382b9eb3e8353f7"


def require(ok, description):
    if not ok:
        raise ValueError(description)


def inputs(data):
    for k, h in data["inputs"].items():
        require(hashlib.sha256((HERE.parent / k).read_bytes()).hexdigest() == h, k)
    points = {}
    aliases = {}
    root = HERE.parent / "records"
    with (root / "timing.csv").open(newline="") as f:
        for row in csv.DictReader(f):
            key = row["first"]
            values = (
                int(row["mapped_fs"]),
                int(row["tt_left_fs"]),
                int(row["tt_right_fs"]),
            )
            require(
                points.setdefault(key, values) == values,
                "duplicate map with different views",
            )
            aliases[row["job"]] = key
    tasks = defaultdict(list)
    with (root / "comparisons.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            name = r["task"]
            hits = tasks[name]
            a, b = (aliases[name + "-" + r[j]] for j in ("first", "second"))
            if int(r["scenarios"]):
                hits.append((a, b, 1))
            if int(r["margin"]):
                hits.append((a, b, -1))
    require(
        len(points) == 361
        and len(tasks) == 37
        and all(len(v) == 6 for v in tasks.values()),
        "query lists",
    )
    return points, tasks


def sign(d):
    return 1 if d > 0 else -1 if d < 0 else 0


def attain(points, trials, model, row, score, threshold):
    """Check the witness, including the limit of an open endpoint."""
    names = row["nodes"]
    scale = row["scale"]
    z = threshold["offsets"]
    code = threshold["threshold"]
    require(
        type(scale) is int
        and scale % 4 == 0
        and scale > 0
        and type(code) is int
        and 0 <= code <= CAP
        and len(set(names)) == len(names)
        and set(names) <= {k for a, b, _ in trials for k in (a, b)}
        and len(z) == len(names) * (2 if model == "separate" else 1)
        and all(type(x) is int and abs(x) * 4 <= scale * code for x in z),
        "bad attaining offsets",
    )

    def values(offset):
        result = {}
        delta = dict(zip(names, offset[: len(names)], strict=True))
        extra = (
            dict(zip(names, offset[len(names) :], strict=True))
            if model == "separate"
            else delta
        )
        for j in {k for a, b, _ in trials for k in (a, b)}:
            x, l, r = points[j]
            u = 0 if model == "routed" else delta.get(j, 0)
            v = extra.get(j, 0)
            result[j] = scale * x + u, max(scale * l + v, scale * r + v)
        return [
            (sign(result[a][0] - result[b][0]), sign(result[a][1] - result[b][1]), w)
            for a, b, w in trials
        ]

    witness = values(z)
    require(
        sum(w for a, b, w in witness if a * b < 0) == score, "local score not attained"
    )
    if code % 2:
        # Project the offset + radius to the preceding whole femtosecond
        # and translate back by the limiting radius. Require the weak
        # closure of every comparison whose coefficient does not cancel.
        p = code * (scale // 4)
        low = p - scale // 4
        limit = [((x + p) // scale) * scale - low for x in z]
        require(all(abs(x) <= low for x in limit), "limiting offsets outside box")
        counts = defaultdict(int)
        for i, j, w in trials:
            counts[tuple(sorted((i, j)))] += w
        for (i, j, _), o, t in zip(trials, witness, values(limit), strict=True):
            if counts[tuple(sorted((i, j)))]:
                require(
                    all(t[k] in (0, o[k]) for k in (0, 1)),
                    "not an open endpoint witness",
                )


def lower_queries(points, trials, mode, result):
    """For each integer score [-3,3], rule out every earlier realization.

    Use fresh variables for original left and right timing errors in the
    two models that permit task-specific routed errors.
    """
    names = sorted({k for a, b, w in trials for k in (a, b)})
    variables = set()
    lines = ["(reset)", "(set-logic QF_LRA)"]

    def add(value, var):
        variables.add(var)
        return f"(+ {4 * value} {var})"

    for i, key in enumerate(names):
        x, left, right = points[key]
        a = add(left, f"l{i}")
        b = add(right, f"l{i}" if mode == "persistent" else f"r{i}")
        m = (
            str(4 * x)
            if mode == "routed"
            else add(x, f"l{i}" if mode == "persistent" else f"m{i}")
        )
        lines.append(f"(define-fun pre{i} () Real {m})")
        lines.append(f"(define-fun post{i} () Real (ite (> {a} {b}) {a} {b}))")
    lines[2:2] = [f"(declare-const {v} Real)" for v in sorted(variables)]
    terms = []
    for x, y, weight in trials:
        i, j = names.index(x), names.index(y)
        op = f"(or (and (< pre{i} pre{j}) (> post{i} post{j})) (and (> pre{i} pre{j}) (< post{i} post{j})))"
        val = "1" if weight > 0 else "(- 1)"
        terms.append(f"(ite {op} {val} 0)")
    lines.append("(define-fun score () Real (+ " + " ".join(terms) + "))")
    queries = 0
    for value in range(-3, 4):
        entry = result.get(str(value))
        if entry is None:
            radius, op = CAP, "<="
        elif entry["threshold"] % 2:
            radius, op = entry["threshold"] - 1, "<="
        else:
            radius, op = entry["threshold"], "<"
            if radius == 0:
                continue
        goal = str(value) if value >= 0 else f"(- {-value})"
        lines.extend(["(push)", f"(assert (= score {goal}))"])
        lines.extend(
            f"(assert (and ({op} (- {radius}) {v}) ({op} {v} {radius})))"
            for v in sorted(variables)
        )
        lines.extend(["(check-sat)", "(pop)"])
        queries += 1
    return lines, queries


def scan(records):
    """Convolve attainable sets at each distinct activation threshold."""
    levels = {r["threshold"] for item in records for r in item["scores"].values()}
    result = {}
    for level in sorted(levels):
        can = {0}
        for row in records:
            part = {int(j) for j, k in row["scores"].items() if k["threshold"] <= level}
            can = {a + b for a in can for b in part}
        for k in can:
            result.setdefault(k, level)
    return result


def verify(document, smt=False):
    require(
        document["approved"] is document["physical"] is False
        and document["status"] == "post_hoc"
        and document["cap_fs"] * 4 == CAP
        and set(document["models"]) == set(MODES),
        "invalid report",
    )
    timing, pairs = inputs(document)
    witnesses, questions = 0, 0
    for mode in MODES:
        doc = document["models"][mode]
        by = doc["tasks"]
        require(by.keys() == pairs.keys(), "missing task")
        script = []
        queries = 0
        for name, trials in pairs.items():
            item = by[name]
            answers = item["scores"]
            require(
                answers
                and all(-3 <= int(k) <= 3 and k == str(int(k)) for k in answers)
                and sum(v["threshold"] == 0 for v in answers.values()) == 1,
                "score domain",
            )
            for score, record in answers.items():
                attain(timing, trials, mode, item, int(score), record)
                witnesses += 1
            if smt:
                lines, n = lower_queries(timing, trials, mode, answers)
                queries += n
                script.extend(lines)
        if smt:
            p = subprocess.run(
                ["z3", "-in"],
                input="\n".join(script) + "\n",
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=480,
                check=False,
            )
            require(
                p.returncode == 0 and p.stdout.split() == ["unsat"] * queries,
                "unresolved or feasible earlier score " + mode + " " + p.stdout[:160],
            )
            questions += queries
        values = scan(by.values())
        low = {k: v for k, v in values.items() if k <= 0}
        spans = {}
        for ps in (0, 1, 2, 5, 10, 25):
            active = [k for k, v in values.items() if v <= ps * 4000]
            spans[str(ps)] = [min(active), max(active)]
        require(
            spans["0"] == [8, 8]
            and doc["summary"]
            == {
                "scores": {str(k): v for k, v in values.items()},
                "first_tie": low.get(0),
                "first_negative": min(
                    (v for k, v in low.items() if k < 0), default=None
                ),
                "first_nonpositive": min(low.values(), default=None),
                "range_at_ps": spans,
            },
            "aggregate scores",
        )
    return witnesses, questions


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--smt", action="store_true")
    args = cli.parse_args()
    data = (HERE / "thresholds.json").read_bytes()
    require(hashlib.sha256(data).hexdigest() == SHA, "changed certificate")
    print("Witnesses and solver queries", *verify(json.loads(data), args.smt))
