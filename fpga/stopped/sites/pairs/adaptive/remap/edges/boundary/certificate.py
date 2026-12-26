"""Exact lower and upper costs for first rejection including control fields."""

import argparse
import json
from collections import Counter
from itertools import chain

from ......check import formatted, need, sha
from ... import model
from .. import verify
from ..precheck import audit, drive
from . import images as im
from . import induction, relation

RESULT = im.HERE / "result.json"
WITNESSES = {(0, 1): (1, 0), (0, 218): (7, 39), (2, 138): (6, 9)}


def partition(name):
    i = im.NAMES.index(name)
    root, expected = verify.PINS[i]
    raw = (verify.HERE.parents[2] / root / "index.json").read_bytes()
    need(sha(raw) == expected, "dictionary identity")
    tr, taps = im.load(name)
    im.fixture(name, tr, taps)
    active = im.reachable(tr, taps)
    # The raw arithmetic reader groups columns by byte equality and verifies
    # that the columns are unique. Its consecutive bits are in this same order.
    by_class = {}
    pairs = []
    for row, (a, b, *key) in enumerate(json.loads(raw)["rows"]):
        if i < 2 and row == 42:
            continue
        by_class.setdefault(tuple(key[:8]), []).append((a, b))
        pairs.append((a, b))
    need(pairs == model.population(len(taps)), "different label order")
    audit.observation(name)
    runs = im.outcomes(name, pairs)
    population = []
    exceptional = []
    for j, labels in enumerate(by_class.values()):
        if (i, j) in WITNESSES:
            pair = WITNESSES[i, j]
            need(
                pair in labels and active.isdisjoint(pair),
                "direct influence on a packing witness",
            )
        for pair in labels:
            length, ok = runs[pair]
            outside = active.isdisjoint(pair)
            if ok:
                need(j == 0, "pass with nontrivial arithmetic")
                if not outside:
                    exceptional.append(pair)
            if not outside and not ok:
                need(length == 1, "optimistic stop unattained")
            population.append((j == 0, outside, length, ok))
    report = {
        "name": name,
        "gates_reaching_control": sorted(active),
        "program": sha(tr.source),
        "observations": audit.JOBS[name][1],
        "passes_with_control_path": sorted([list(t) for t in exceptional]),
        "isolation": relation.relation(name, tr, taps, sorted(exceptional)),
        "induction": induction.prove(name, tr),
        "labels": len(population),
        "accepted": sum(q[3] for q in population),
        "cost": sum(q[2] for q in population),
    }
    return population, report


def mask(cases, column):
    return sum(1 << k for k, row in enumerate(cases) if row[column])


def profiles(actions, active):
    # Prefix intersections make two addresses interchangeable on every
    # subset of the projected population. Counts remain per raw address.
    choices = Counter()
    for a, b, c in actions:
        first = active & a
        second = first & b
        choices[first, second, second & c] += 1
    return choices


def optima(active, choices, budget):
    """Count every cost-minimizing ordered triple for the relaxed problem."""
    states = {active: (0, 1)}
    sizes = []
    for stage in (1, 2, 3):
        following = {}
        for state, (spent, multiplicity) in states.items():
            base = spent + state.bit_count()
            for (a, b, c), count in choices.items():
                remaining = state & c
                if stage == 3 and remaining:
                    continue
                total = base + (state & a).bit_count() + (state & b).bit_count()
                # Every survivor requires at least one more first comparison.
                if total + remaining.bit_count() > budget:
                    continue
                prior, ways = following.get(remaining, (budget + 1, 0))
                if total < prior:
                    following[remaining] = (total, count * multiplicity)
                elif total == prior:
                    following[remaining] = (prior, ways + count * multiplicity)
        sizes.append(len(following))
        states = following
    need(set(states) == {0} and states[0][0] == budget, "lower or upper cost mismatch")
    return {"states_at_or_below": sizes, "triples": states[0][1]}


def compute():
    f, _, healthy, actions = verify.inventory(verify.source())
    blocks, images = zip(*(partition(name) for name in im.NAMES), strict=True)
    cases = list(chain.from_iterable(blocks))
    need(f == (1 << len(cases)) - 1 and healthy == mask(cases, 0), "class weights")
    clean = mask(cases, 1)
    passes = mask(cases, 3)
    target = clean & ~healthy
    never = clean & healthy
    optimistic = f & ~(passes | target)
    need(
        never & ~passes == 0 and passes & ~healthy == 0 and target & passes == 0,
        "arithmetic partition",
    )
    tail = target
    observed = 0
    cost = 0
    stops = {}
    for step, survive in enumerate(
        chain.from_iterable(actions[x] for x in drive.INPUTS), 1
    ):
        cost += tail.bit_count()
        lost = tail & ~survive
        actual = (
            sum(1 << j for j, (_, _, n, _) in enumerate(cases) if step == n) & target
        )
        need(lost == actual, "a projected label stopped on the wrong trial")
        stops[str(step)] = lost.bit_count()
        observed |= lost
        tail &= survive
    need(observed == target and not tail, "incomplete screen")
    # The zero-difference cases always consume nine comparisons. All
    # remaining cases get a single comparison even if a change is impossible
    # at that address. A matching schedule makes the relaxation sharp.
    bound = cost + 9 * passes.bit_count() + optimistic.bit_count()
    need(bound == sum(row[2] for row in cases), "positive cost gap")
    options = profiles(actions, target)
    need(sum(options.values()) == 65536, "missing addresses")
    # The lower-bound reader iterates the uncompressed 65,536 actions at
    # every live state, including addresses already used on that path.
    lower = verify.lower(target, actions, cost)
    return {
        **im.manifest(),
        "images": list(images),
        "order": list(drive.INPUTS),
        "arithmetic_source": im.ARITHMETIC,
        "serial_summary": im.SUMMARY,
        "projected_labels": target.bit_count(),
        "disconnected_passes": never.bit_count(),
        "other_first_stops": optimistic.bit_count(),
        "all_passes": passes.bit_count(),
        "detected": len(cases) - passes.bit_count(),
        "population": len(cases),
        "projected_stops": stops,
        "projected_cost": cost,
        "minimum_addresses": 3,
        "minimum_transactions": bound,
        "projection": {
            "witnesses": [[i, j, a, b] for (i, j), (a, b) in sorted(WITNESSES.items())],
            "distinct_prefixes": len(options),
            "strictly_cheaper": lower,
            **optima(target, options, cost),
        },
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--record", action="store_true")
    opts = ap.parse_args()
    result = compute()
    if opts.record:
        with RESULT.open("xb") as out:
            out.write(formatted(result))
    need(RESULT.read_bytes() == formatted(result), "recomputed quantities")
    print(
        "Minima",
        result["minimum_addresses"],
        "addresses,",
        result["minimum_transactions"],
        "trials",
    )
    print("Detected", result["detected"], "of", result["population"], "digital labels")
    print("Optimal triples for the projection only", result["projection"]["triples"])
    print("HOLD. No inference about hardware reliability.")


if __name__ == "__main__":
    main()
