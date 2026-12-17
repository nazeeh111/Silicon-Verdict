"""Independent implication encoding and minimum-cardinality probe search.

Each selected probe imposes a disjunction of possible witnesses for each
required slower method. This module does not import the deletion algorithm.
"""

import argparse
import json
import subprocess
from collections import defaultdict
from pathlib import Path

from asic.fourway import independent as source

from ..model import digest, require, sha

HERE = Path(__file__).resolve().parent
DATA = HERE / "estimates"
SOURCE = DATA / "suites.json"
REPORT = DATA / "proof.json"
CORNERS = ("ff", "tt", "ss")
MODES = ("four", "exchange4")


def indexes(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask ^= bit


def inputs():
    """Reconstruct all conditional periods directly from the pinned raw lanes."""
    files = {name: (source.HERE / name).read_bytes() for name in source.INPUTS}
    raw = source.read(files, "support.json.gz")
    target = source.read(files, "outcome.json")["layouts"]
    values = {}
    responses = {
        m: source.read(files, f"queries/{m}/{m}-result.json")["answers"] for m in MODES
    }
    for row in raw["rows"]:
        key = f"w{row['word']:05d}-{row['bit']}"
        point = {}
        for mode in MODES:
            for view in CORNERS:
                slots = defaultdict(list)
                for addr, symbol in enumerate(source.LAYOUTS[mode], 6):
                    path = raw["paths"][mode][row["links"][mode][addr - 6]]
                    require(
                        path["lane"] == addr and path["output"] == row["bit"],
                        "wrong endpoint",
                    )
                    result = responses[mode][path["scripts"][view]]
                    require(result["status"] == "exact", "missing cost")
                    t = result["period_fs"]
                    point[mode, view, addr] = t
                    slots[symbol].append(t)
                for name, samples in slots.items():
                    require(len(samples) == 2, "coverage")
                    point[mode, view, name] = max(samples)
        values[key] = point
    return target, values


def tests(target, views, whole):
    comparisons = []
    controls = {}
    for view in views:
        for mode in MODES:
            row = target[mode]["static"][view]
            best = min(row["worst_fs"], key=row["worst_fs"].get)
            for a, x in row["worst_fs"].items():
                for b, y in row["worst_fs"].items():
                    if x < y and (whole or a == best):
                        comparisons.append(((mode, view, a), (mode, view, b)))
            for j in range(6, 14):
                controls[mode, view, j] = row["ceiling_fs"]
    return comparisons, controls


def encoding(points, pairs, guard, threshold, screen):
    """Return (selected item or unconditional, mask of possible supporters)."""
    clauses = set()
    n = len(points)
    all_items = (1 << n) - 1
    clauses.add((None, all_items))
    for x, y in pairs:
        # Traverse in descending order on the RHS instead of comparing
        # each selected LHS to a global maximum.
        sequence = sorted(range(n), key=lambda j: points[j][y], reverse=True)
        top = 0
        support = 0
        for i in sorted(range(n), key=lambda j: points[j][x], reverse=True):
            while top < n and points[sequence[top]][y] >= points[i][x] + threshold:
                support |= 1 << sequence[top]
                top += 1
            if not support & (1 << i):
                clauses.add((i, support))
    if screen:
        for lane, ceiling in guard.items():
            mask = sum(
                1 << i for i, r in enumerate(points) if r[lane] > ceiling + 50000
            )
            clauses.add((None, mask))
    return sorted(clauses, key=lambda z: (-1 if z[0] is None else z[0], z[1]))


def supported(clauses, selection):
    return all(
        (k is not None and not selection & (1 << k)) or selection & options
        for k, options in clauses
    )


def close(clauses, n):
    """Set the complement by forward chaining, starting with no forbidden item."""
    unavailable = 0
    while True:
        previous = unavailable
        for parent, allowed in clauses:
            if allowed & ~unavailable:
                continue
            if parent is None:
                return 0
            unavailable |= 1 << parent
        if previous == unavailable:
            return ((1 << n) - 1) ^ unavailable


def minimum(clauses, active, upper):
    """A partial selection must meet every consequent it already activates."""
    required = defaultdict(set)
    for parent, mask in clauses:
        if parent is None or (1 << parent) & active:
            required[parent].add(mask & active)
    for budget in range(1, upper + 1):
        visited = set()

        def search(pick, visited=visited, budget=budget):
            if pick in visited:
                return None
            visited.add(pick)
            unmet = [
                v for k in (None, *indexes(pick)) for v in required[k] if not v & pick
            ]
            if not unmet:
                return pick
            if pick.bit_count() >= budget:
                return None
            next_options = min(unmet, key=lambda v: (v.bit_count(), v))
            for k in indexes(next_options):
                found = search(pick | (1 << k))
                if found is not None:
                    return found
            return None

        solution = search(0)
        if solution is not None:
            require(supported(clauses, solution), "incorrect minimum witness")
            return solution
    raise ValueError("published witness not found")


def union(names):
    if not names:
        return "false"
    return names[0] if len(names) == 1 else "(or " + " ".join(names) + ")"


class Solver:
    def __init__(self, n):
        self.n = n
        self.lines = ["(set-logic QF_LIA)"] + [
            f"(declare-const x{i} Bool)" for i in range(n)
        ]
        self.expected = []

    def check(self, extra, expected):
        self.lines.extend(["(push 1)", f"(assert {extra})", "(check-sat)", "(pop 1)"])
        self.expected.append("sat" if expected else "unsat")

    def verify(self, clauses, selection, least):
        self.lines.append("(push 1)")
        for parent, mask in clauses:
            data = [] if parent is None else [f"(not x{parent})"]
            self.lines.append(
                "(assert " + union(data + [f"x{i}" for i in indexes(mask)]) + ")"
            )
        self.check("true", bool(selection))
        if selection:
            # A feasible set containing any extra profile would refute maximality.
            self.check(
                union([f"x{i}" for i in range(self.n) if not selection & (1 << i)]),
                False,
            )
        if least is not None:
            self.lines.append("(push 1)")
            # At least j selected among the first i, encoded only with Booleans.
            k = least.bit_count()
            prev = ["true"] + ["false"] * k
            for i in range(self.n):
                cur = ["true"]
                for j in range(1, k + 1):
                    name = f"c{i}_{j}"
                    self.lines.append(f"(declare-const {name} Bool)")
                    self.lines.append(
                        f"(assert (= {name} (or {prev[j]} (and x{i} {prev[j - 1]}))))"
                    )
                    cur.append(name)
                prev = cur
            self.check(f"(not {prev[k]})", False)
            self.lines.append("(pop 1)")
        self.lines.append("(pop 1)")

    def finish(self, solve):
        raw = ("\n".join([*self.lines, "(exit)"]) + "\n").encode()
        if solve:
            for cli in (["z3", "-in"], ["cvc5", "--lang", "smt2", "--incremental"]):
                p = subprocess.run(
                    cli, input=raw, capture_output=True, check=False, timeout=1200
                )
                require(
                    p.returncode == 0
                    and not p.stderr
                    and p.stdout.decode().split() == self.expected,
                    f"{cli[0]} disagrees {p.stdout[-200:]!r} {p.stderr[-200:]!r}",
                )
        return {"smt_sha256": digest(raw), "answers": self.expected}


def analyze(solve=False):
    target, values = inputs()
    ref = json.loads(SOURCE.read_bytes())
    keys = sorted(values)
    require(
        ref["index"] == keys and len(keys) == 818 and not ref["physical"],
        "different probe menu",
    )
    require(sha(HERE / "suite-plan.md") == ref["plan_sha256"], "different plan")
    require(sha(DATA / "probes.csv") == ref["source_rows_sha256"], "different rows")
    result = {}
    # Group on the raw lane signatures across all corners, preserving IDs.
    lookup = {}
    for key in keys:
        r = values[key]
        group = tuple(
            r[m, v, lane] for m in MODES for v in CORNERS for lane in range(6, 14)
        )
        lookup.setdefault(group, []).append(key)
    ids = list(lookup.values())
    index = {tag: i for i, g in enumerate(ids) for tag in g}
    points = [values[g[0]] for g in ids]
    for name, book in ref["results"].items():
        scope, rule, screen = name.split("/")
        gated = screen == "screened"
        views = CORNERS if scope == "all" else [scope]
        checks, guard = tests(target, views, rule == "order")
        require(
            len(checks) == book["comparisons"]
            and len(guard) * int(gated) == book["guard_tests"],
            "different constraints",
        )
        failures = {}
        for (m, v, i), ceiling in guard.items():
            gap = max(p[m, v, i] for p in points) - ceiling
            if gap <= 50000:
                failures[f"{v}/{m}/control<{i}"] = gap
        require(
            set(failures) == set(book["control_failures"]),
            "conflicting control verdict",
        )
        question = Solver(len(points))
        trials = {}
        objectives = {"nominal": 1, "relaxed": -49999, "robust": 50001}
        if book["max_lead_fs"] is not None:
            peak = book["max_lead_fs"]
            objectives.update(maximum=peak, above_maximum=peak + 1)
        else:
            require(gated and failures, "missing maximum")
        require(set(objectives) == set(book["trials"]), "absent question")
        for kind, threshold in objectives.items():
            record = book["trials"][kind]
            require(record["minimum_fs"] == threshold, "changed margin")
            clauses = encoding(points, checks, guard, threshold, gated)
            active = close(clauses, len(points))
            keep = [t for j in indexes(active) for t in ids[j]]
            deleted = [i for step in record["rounds"] for i in step["deleted"]]
            require(
                len(keep) == record["count"]
                and sorted(keep + [keys[i] for i in deleted]) == keys,
                "wrong greatest solution",
            )
            require(
                (not active or supported(clauses, active))
                and (kind != "above_maximum" or not active)
                and (kind != "maximum" or active),
                "wrong maximum lead",
            )
            least = None
            if keep:
                declared = record["witness"]
                mask = sum(1 << index[t] for t in declared)
                require(
                    mask.bit_count() == len(declared) and supported(clauses, mask),
                    "bad witness",
                )
                require(
                    min(
                        max(values[t][b] for t in declared)
                        - max(values[t][a] for t in declared)
                        for a, b in checks
                    )
                    == record["witness_lead_fs"]
                    and min(
                        max(values[t][l] for t in declared) - c
                        for l, c in guard.items()
                    )
                    == record["witness_control_fs"],
                    "witness margins",
                )
                if scope == "all" and kind in ("nominal", "robust", "maximum"):
                    least = minimum(clauses, active, len(declared))
            question.verify(clauses, active, least)
            detail = {"implications": len(clauses), "admissible": len(keep)}
            if least is not None:
                subset = [ids[i][0] for i in indexes(least)]
                detail["minimum_witness"] = subset
                detail["lead_fs"] = min(
                    max(values[t][b] for t in subset)
                    - max(values[t][a] for t in subset)
                    for a, b in checks
                )
                require(detail["lead_fs"] >= threshold, "failed witness")
            trials[kind] = detail
        result[name] = {
            "controls_at_full_menu_fs": failures,
            "trials": trials,
            **question.finish(solve),
        }
        print(name, len(question.expected), "checks", flush=True)
    require(len(result) == 16, "suite count")
    return {
        "schema": "sv-four-suite-independent-1",
        "source_sha256": sha(SOURCE),
        "evidence": "conditional_asic_simulation",
        "physical": False,
        "authorizes_operation": False,
        "all_corner_lane_profiles": len(ids),
        "questions": result,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--solve", action="store_true")
    opts = cli.parse_args()
    doc = analyze(opts.solve)
    data = (json.dumps(doc, sort_keys=True, indent=2) + "\n").encode()
    if opts.record:
        with REPORT.open("xb") as f:
            f.write(data)
    require(data == REPORT.read_bytes(), "changed certificate")
    size = sum(len(q["answers"]) for q in doc["questions"].values())
    print(
        size,
        "queries",
        "checked with Z3 and cvc5" if opts.solve else "reconstructed without solvers",
        sha(REPORT),
    )


if __name__ == "__main__":
    main()
