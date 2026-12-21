"""Fit common diagnostic inputs after the transfer experiment.

The optimizer operates on full response classes, never on physical-site
labels. The compact lower bounds use only named pairs of archived cases.
"""

import argparse
from collections import Counter
from itertools import product
from pathlib import Path

from .. import diagnosis as d
from ..check import formatted, need, sha
from . import constraints as c
from .simulate import HERE

OUTPUT = HERE / "minimum.json"
DATA = "002fdf0fddfda244a3ada708f72a2afab593762a9bbdc4d76e8217f3045a36bc"
ROBUST = "c7ae22dd5940c3b30867321ff29a7ea78108ead0"
PLAN = "5406158225d162e28b136d8c9a23d2ca9109ed40a3095ace28cd156e43b91fab"
# Explicit primal witnesses. All use Q=0. No reliance on a solver status.
TWICE = [17, 26, 53, 61, 77, 94, 109, 127]
THRICE = [21, 23, 24, 37, 52, 55, 58, 59, 77, 83, 86, 95]
# After picking disjoint obligations, cover all remaining choices of four
# residues by predicates they fail. See the direct proof in minimum.md.
OBSTRUCTION = [
    3,
    4,
    80,
    29,
    31,
    28,
    60,
    150,
    13,
    34,
    32,
    43,
    25,
    24,
    39,
    44,
    33,
    189,
    58,
    35,
]
SIZES = {"diagnose": 208380, "detect": 910}


def collapse(core):
    # Keep one input for each truth pattern over the antichain. Then remove
    # dominated patterns. This second reduction is only for single coverage.
    blocks = [(c.ALL, 0)]
    for j, mask in enumerate(core):
        fresh = []
        for domain, bits in blocks:
            hit = domain & mask
            if hit:
                fresh.append((hit, bits | (1 << j)))
            if hit != domain:
                fresh.append((domain ^ hit, bits))
        blocks = fresh
    need(sum(s.bit_count() for s, _ in blocks) == 65536, "lost input")
    options = {bits: d.first(s) for s, bits in blocks}
    good = {
        r: pos
        for r, pos in options.items()
        if not any(r != s and r & s == r for s in options)
    }
    need(len(options) == len(blocks), "coalesced distinct choices")
    return len(options), good


def search(core, upper):
    n, patterns = collapse(core)
    all_rows = (1 << len(core)) - 1
    can = [[mask for mask in patterns if mask >> i & 1] for i in range(len(core))]
    need(all(can), "unreachable row")
    order = sorted(range(len(core)), key=lambda i: len(can[i]))

    def solve(required, cost, visits):
        visits[cost] += 1
        if not required:
            return []
        if cost == 0:
            return None
        i = next(i for i in order if (required >> i) & 1)
        for cover in sorted(
            can[i], key=lambda x: (-(x & required).bit_count(), patterns[x])
        ):
            after = required & ~cover
            if cost == 1 and after:
                continue
            suffix = solve(after, cost - 1, visits)
            if suffix is not None:
                return [patterns[cover], *suffix]
        return None

    work = []
    for k in range(1, upper + 1):
        visits = [0] * (k + 1)
        answer = solve(all_rows, k, visits)
        work.append(sum(visits))
        if answer is not None:
            need(k == len(answer) == len(set(answer)), "incomplete search")
            return sorted(answer), {
                "patterns": n,
                "maximal_patterns": len(patterns),
                "visits_by_budget": work,
            }
    raise ValueError("greedy bound violated")


def histogram(masks, choices):
    need(
        all(type(i) is int and 0 <= i < 65536 for i in choices)
        and len(set(choices)) == len(choices),
        "unique input list",
    )
    chosen = sum(1 << i for i in choices)
    hist = Counter()
    for mask, multiplicity in masks.items():
        hist[(mask & chosen).bit_count()] += multiplicity
    return [hist[j] for j in range(len(choices) + 1)]


def certificate(core, first, task):
    basis = []
    union = 0
    for m in core:
        if not union & m:
            basis.append(m)
            union |= m
    proof = {"disjoint": [first[m] for m in basis]}
    if task == "detect":
        need(len(basis) == 3, "detection packing")
        return 3, proof
    need(len(basis) == 4, "diagnosis packing")
    extra = [core[i] for i in OBSTRUCTION]
    # All 512 consecutive copies of each 128-bit predicate must agree.
    for m in [*basis, *extra]:
        need((m >> 128) == (m & (c.ALL >> 128)), "nonperiodic predicate")
    dispatch = [
        sum(1 << j for j, m in enumerate(extra) if not (m >> i) & 1) for i in range(128)
    ]
    choices = [[dispatch[i] for i in range(128) if (m >> i) & 1] for m in basis]
    checked = 0
    for a, b, e, f in product(*choices):
        need(a & b & e & f, "surviving four-input cover")
        checked += 1
    return 5, {
        **proof,
        "period": 128,
        "sizes": list(map(len, choices)),
        "others": [first[m] for m in extra],
        "products": checked,
    }


def fit(data):
    need(
        sha((HERE / "transfer/outcomes.json").read_bytes()) == DATA
        and sha((HERE / "reserve-plan.md").read_bytes()) == PLAN,
        "evidence or contract",
    )
    result = {}
    for task in ("detect", "diagnose"):
        weights, first = data[task]
        need(
            sum(weights.values()) == SIZES[task] and set(weights) == set(first),
            "cohort",
        )
        core = d.smaller(weights)
        print(task, len(weights), len(core), flush=True)
        greedy = d.greedy(weights)
        selected, log = search(core, len(greedy))
        lower, proof = certificate(core, first, task)
        k = len(selected)
        prefix = 1 + max(d.first(t) for t in weights)
        greedy_schedule = [s["input"] for s in greedy]
        reference = [6] if task == "detect" else [19, 30, 47]
        hist = histogram(weights, selected)
        need(k == lower and not hist[0], "gap")
        result[task] = {
            "minimum": k,
            "inputs": selected,
            "pairs": SIZES[task],
            "lower": proof,
            "requirements": len(weights),
            "undominated": len(core),
            "search": log,
            "distances": hist,
            "greedy": greedy,
            "prefix_needs": prefix,
            "remaining_at_minimum": {
                "fitted": 0,
                "ascending": histogram(weights, range(k))[0],
                "greedy": histogram(weights, greedy_schedule[:k])[0],
            },
            "previous": {
                "inputs": reference,
                "unresolved": histogram(weights, reference)[0],
            },
        }
        print(task, selected, result[task]["remaining_at_minimum"], flush=True)
    covers = []
    for k, probes in [(2, TWICE), (3, THRICE)]:
        hist = histogram(data["diagnose"][0], probes)
        need(
            len(probes) == 4 * k and sum(hist[:k]) == 0 and hist[k] > 0,
            "insufficient distance",
        )
        covers.append(
            {
                "distance": k,
                "lower": 4 * k,
                "minimum": len(probes),
                "inputs": probes,
                "distances": hist,
            }
        )
        print("distance", k, probes, hist, flush=True)
    return {
        "fit_after": c.AFTER,
        "extension": ROBUST,
        "scores": DATA,
        "objectives": result,
        "diagnosis_multicover": covers,
        "fractional_minimum": 4,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


def model(masks, distance):
    # Optional constructive search. The lower bound spans the full
    # input space and does not depend on this restricted search.
    need(distance in (2, 3), "distance")
    yield "(set-logic QF_FD)"
    for i in range(128):
        yield f"(declare-const v{i} Bool)"
    group = " ".join(f"v{i}" for i in range(128))
    yield f"(assert ((_ at-most {4 * distance}) {group}))"
    for m in d.smaller(masks):
        fields = " ".join(f"v{i}" for i in range(128) if m >> i & 1)
        yield f"(assert ((_ at-least {distance}) {fields}))"
    yield "(check-sat)"
    yield "(get-model)"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cache",
        type=Path,
        help="local search scratch from constraints --dump, independently check the certificate",
    )
    opt = parser.add_mutually_exclusive_group()
    opt.add_argument("--record", action="store_true")
    opt.add_argument("--model", type=int, choices=(2, 3))
    args = parser.parse_args()
    data = c.read(args.cache) if args.cache else c.collect(not args.model)
    if args.model:
        print("\n".join(model(data["diagnose"][0], args.model)))
    else:
        buf = formatted(fit(data))
        if args.record:
            with OUTPUT.open("xb") as f:
                f.write(buf)
        need(OUTPUT.read_bytes() == buf, "unexpected optimization")
        print(sha(buf), "fitted to the existing digital responses. HOLD")
