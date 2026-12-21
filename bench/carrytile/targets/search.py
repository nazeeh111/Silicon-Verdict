"""Optimize visibility of a retained result at the previously selected bit positions."""

import argparse
import json
from collections import Counter
from functools import reduce
from math import prod
from operator import or_
from pathlib import Path

from bench.carrytile import protocol
from bench.carrytile.preload import design
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
PLAN = "cca883489911973f13ca8d727ef16f237798a65e7e9549e69f88d3b734162496"
REVISION = "851ad80e0b87c9f2c774bd6ef679cb59e3e5e5bc"
PRELOAD = "74654899cf96f01340c06454dbaa7e419aac8cf63d4c0655ef4986b6a94606a7"
ORDER = tuple(range(1, 792, 4))
VIEWS = ("tt", "ff", "ss")
RULES = ("strict", "modular")
BASE = ("original", "swapped", "alternating", "coupled")
FIXED = (253, 261)
LIMIT = 2**32 - 1
TABLE = HERE / "inputs.json"
REPORT = HERE / "findings.json"


def byte(word, j):
    return (word >> (8 * j)) & 255


def masks():
    """One entry per physical lane, preserving multiplicity of ties and missing paths."""
    out = {i: [] for i in ORDER}
    for mode in sorted(protocol.MODES):
        for corner in VIEWS:
            tab = protocol.estimates(mode, corner, ORDER)
            for i in ORDER:
                row = tab["cases"][str(i)]
                for lane in row["lanes"]:
                    bits = lane["target_bits"]
                    require(
                        len(set(bits)) == len(bits) and all(0 <= j < 32 for j in bits),
                        "target bits",
                    )
                    out[i].append(sum(1 << k for k in bits))
    require(all(len(v) == 36 for v in out.values()), "view count")
    return out


def options(inputs, necessary, final, rule):
    """Conditional on P, each byte can be searched on its own."""
    old_a, old_q = inputs
    p = old_a ^ old_q
    g = old_a & old_q
    answers = design.answers(old_a, old_q)
    groups = []
    for j in range(4):
        fixed = 127 if j == 3 and rule == "modular" else 255
        values = [byte(v, j) for v in answers]
        seen = []
        for a in range(256):
            q = a ^ byte(p, j)
            if ((a & q) ^ byte(g, j)) & fixed:
                continue
            visible = ((q ^ byte(final, j)) & byte(necessary, j)).bit_count()
            distance = min((q ^ v).bit_count() for v in values)
            seen.append((a, q, visible, distance))
        groups.append(seen)
    return groups


def choose(banks, floors):
    """Count all maximizers before breaking ties by local distance, then A."""
    winners, counts, feasible = [], [], []
    for col, minimum in zip(banks, floors, strict=True):
        eligible = [v for v in col if v[3] >= minimum]
        if not eligible:
            return None
        feasible.append(len(eligible))
        best = max(v[2] for v in eligible)
        ties = [v for v in eligible if v[2] == best]
        counts.append(len(ties))
        winners.append(max(ties, key=lambda v: (v[3], -v[0])))
    return {
        "a": int.from_bytes(bytes(v[0] for v in winners), "little"),
        "q": int.from_bytes(bytes(v[1] for v in winners), "little"),
        "exposed": sum(v[2] for v in winners),
        "distances": [v[3] for v in winners],
        "optimal": prod(counts),
        "feasible": prod(feasible),
    }


def paper(rule):
    """The primary question couples two different inputs across both layouts."""
    # Each occurrence counts, including the duplicated high targets in a pair.
    targets = ((30, 31, 29, 31), (31, 30, 31, 30))
    banks = [options((0, (1 << k) - 1), 0, (1 << k) - 1, rule) for k in (31, 32)]
    counts, optima, left = [], [], []
    for col in range(4):
        tables = [
            {
                a: q
                for a, q, _, d in banks[z][col]
                if d >= (3 if col == 3 and z == 0 else 4)
            }
            for z in (0, 1)
        ]
        scores = {}
        for a in set(tables[0]) & set(tables[1]):
            scores[a] = sum(
                ((tables[z][a] ^ byte((1 << (31 + z)) - 1, col)) >> (bit % 8)) & 1
                for z in (0, 1)
                for bit in targets[z]
                if bit // 8 == col
            )
        counts.append(len(scores))
        best = max(scores.values())
        keep = [k for k, v in scores.items() if v == best]
        optima.append(len(keep))
        left.append(min(keep))
    a = int.from_bytes(bytes(left), "little")
    q = [a ^ ((1 << k) - 1) for k in (31, 32)]
    readings = [
        [int(bool((q[z] ^ ((1 << (31 + z)) - 1)) & (1 << bit))) for bit in targets[z]]
        for z in (0, 1)
    ]
    return {
        "a": a,
        "q": q,
        "exposed": sum(map(sum, readings)),
        "readings": readings,
        "optimal": prod(optima),
        "feasible": prod(counts),
        "optimal_byte_counts": optima,
        "feasible_byte_counts": counts,
    }


def stimulus(tests, index):
    """The two common-A constraints override the panel rule for the nominated pair."""
    if index in FIXED:
        common = tests["examples"]["modular"]
        return common["a"], common["q"][FIXED.index(index)]
    selection = tests["rows"][str(index)]["rules"]["modular"]["protected"]
    return selection["a"], selection["q"]


def exposure(original, target, positions, a, q):
    p, b = original
    require(
        (p ^ b) == (a ^ q) and (p + b - a - q) % 2**32 == 0,
        "arithmetic or carry propagation changed",
    )
    mask = reduce(or_, positions)
    diff = q ^ target
    distances = design.score(q, design.answers(a, q))
    return {
        "settings": 1,
        "union_bits": mask.bit_count(),
        "exposed_bits": (mask & diff).bit_count(),
        "all_union_exposed": int(mask != 0 and (mask & diff) == mask),
        "unavailable_lanes": positions.count(0),
        "eligible_lanes": sum(t != 0 for t in positions),
        "all_lane_bits_exposed": sum(t != 0 and (t & diff) == t for t in positions),
        "at_least_one_lane_bit_exposed": sum(bool(t & diff) for t in positions),
        "selected_occurrences": sum(t.bit_count() for t in positions),
        "exposed_occurrences": sum((t & diff).bit_count() for t in positions),
        "word_unchanged": int(not diff),
        "byte_distance_" + str(min(distances)): 1,
    }


def search():
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "different target plan")
    require(digest(design.LOCK.read_bytes()) == PRELOAD, "different byte solutions")
    prior = json.loads(design.LOCK.read_bytes())
    check = {
        "schema": "sv-targets-1",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "plan": PLAN,
        "revision": REVISION,
        "byte_solutions": PRELOAD,
        "paths": protocol.COMMON,
    }
    table = {**check, "examples": {rule: paper(rule) for rule in RULES}, "rows": {}}
    locations = masks()
    plans = {name: Counter() for name in (*BASE, "applied")}
    for rule in RULES:
        plans.update(
            {f"{rule}_{choice}": Counter() for choice in (*range(5), "protected")}
        )
    tradeoffs = {rule: Counter() for rule in RULES}
    for index in ORDER:
        saved = prior["rows"][index // 8]["policies"]
        trial = protocol.TRIALS[index]
        inputs = trial.operands()
        final = (sum(inputs) + (trial.carry ^ 1)) & LIMIT
        lanes = locations[index]
        union = reduce(or_, lanes)
        row = {"union": union, "rules": {}}
        table["rows"][str(index)] = row
        for policy in BASE:
            selected = saved[policy]
            plans[policy].update(
                exposure(inputs, final, lanes, selected["a"], selected["q"])
            )
        floors = saved["coupled"]["byte_minimum"]
        for rule in RULES:
            groups = options(inputs, union, final, rule)
            solutions = {str(f): choose(groups, [f] * 4) for f in range(5)}
            solutions["protected"] = choose(groups, floors)
            row["rules"][rule] = solutions
            for floor, solution in solutions.items():
                counter = plans[f"{rule}_{floor}"]
                if solution is None:
                    counter["impossible"] += 1
                    continue
                stats = exposure(inputs, final, lanes, solution["a"], solution["q"])
                require(
                    solution["exposed"] == stats["exposed_bits"], "different bit counts"
                )
                counter.update(stats)
            x, y = solutions["0"], solutions["protected"]
            tradeoffs[rule].update(
                sacrificed_bits=x["exposed"] - y["exposed"],
                protected_loses_bits=int(x["exposed"] > y["exposed"]),
                priority_lowers_worst_byte=int(min(x["distances"]) < min(floors)),
                priority_lowers_a_byte=int(
                    any(a < b for a, b in zip(x["distances"], floors, strict=True))
                ),
            )
        plans["applied"].update(exposure(inputs, final, lanes, *stimulus(table, index)))
    report = {
        **check,
        "inputs": digest(encode(table)),
        "examples": table["examples"],
        "rules": plans,
        "tradeoffs": tradeoffs,
    }
    return table, report


def encode(table):
    return (
        json.dumps(table, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    table, report = search()
    items = {TABLE: encode(table), REPORT: formatted(report)}
    if args.record:
        require(not any(p.exists() for p in items), "preserve published inputs")
        for path, body in items.items():
            with path.open("xb") as f:
                f.write(body)
    require(
        all(p.read_bytes() == data for p, data in items.items()), "changed solution"
    )
    print("Fixed pair", report["examples"])
    print(
        "Per rule: settings, exposed union bits, all targets exposed in lane, selected faults detected"
    )
    for name, counts in report["rules"].items():
        print(
            name,
            *(
                counts[key]
                for key in (
                    "settings",
                    "exposed_bits",
                    "all_lane_bits_exposed",
                    "exposed_occurrences",
                )
            ),
        )
    print(report["tradeoffs"])
    print("Inputs", report["inputs"])


if __name__ == "__main__":
    main()
