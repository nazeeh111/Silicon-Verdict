"""Reconstruct a nested diagnostic from the four recorded digital configurations.

This is a search for a witness only. The independent lower argument and direct
distance checks in fixed.py and sequence.py do not invoke the search procedure.
"""

import argparse
import json
import re
import subprocess
from functools import lru_cache
from itertools import combinations, combinations_with_replacement, product
from pathlib import Path

from .... import diagnosis as bits
from ....check import need
from . import fixed, sequence

KS = (0, 1, 2, 3, 32, 33, 34, 35)
LOW = (1 << 128) - 1


def positions(mask):
    while mask:
        v = mask & -mask
        yield v.bit_length() - 1
        mask -= v


def requirements(images):
    distinct = set()
    health = set()
    for idx, rows in enumerate(images):
        table = {}
        groups = [
            tuple(table.setdefault(col, len(table)) for col in row) for row in rows
        ]
        cols = list(table)

        @lru_cache(maxsize=13000)
        def unequal(i, j, columns=cols):
            return bits.different(columns[i], columns[j])

        for left, right in combinations(range(len(groups)), 2):
            mask = 0
            for a, b in zip(groups[left], groups[right], strict=True):
                if a != b:
                    mask |= unequal(min(a, b), max(a, b))
                if mask == bits.FULL:
                    break
            need(mask != 0, "unseparated classes")
            distinct.add(mask)
            if not left:
                health.add(mask)
        unequal.cache_clear()
        print("image", idx, "unique requirements so far", len(distinct), flush=True)
    full = bits.smaller(distinct)
    healthy = bits.smaller(health)
    need(
        (len(distinct), len(full), len(healthy)) == (8423, 603, 41),
        "constraint inventory",
    )
    return full, healthy


def project(mask):
    # At least one input in this residue class could help. Different
    # constraints may require different Q values. This is only a relaxation.
    for step in range(15, 6, -1):
        half = 1 << step
        mask = (mask | (mask >> half)) & ((1 << half) - 1)
    return mask


def projection(rows):
    return bits.smaller(set(map(project, rows)))


def reduce_schedules(rows, healthy, packing):
    masks = projection(rows)
    tests = projection(healthy)
    need(len(masks) == 330 and len(tests) == 33, "projected requirements")
    # The first three buckets cover the independent healthy obligations.
    a, b, c, other = (list(positions(packing[j])) for j in (0, 2, 3, 1))
    partial = [
        v for v in product(a, b, c) if all(sum(1 << i for i in v) & q for q in tests)
    ]
    need(len(partial) == 29, "projected detecting triples")
    last = list(combinations_with_replacement(other, 2))
    both = [
        sum(1 << t for t, (u, v) in enumerate(last) if (m >> u) & (m >> v) & 1)
        for m in masks
    ]
    one = [
        sum(1 << t for t, (u, v) in enumerate(last) if ((m >> u) | (m >> v)) & 1)
        for m in masks
    ]
    covered = [
        sum(1 << j for j, m in enumerate(masks) if m >> i & 1) for i in range(128)
    ]
    all_rows = (1 << len(masks)) - 1
    for triple in partial:
        for extra in product(a, b, c):
            prefix = (*triple, *extra)
            zero, single = all_rows, 0
            for x in prefix:
                hit = covered[x]
                single, zero = (single & ~hit) | (zero & hit), zero & ~hit
            valid = (1 << len(last)) - 1
            for j in positions(zero):
                valid &= both[j]
                if not valid:
                    break
            if not valid:
                continue
            for j in positions(single):
                valid &= one[j]
                if not valid:
                    break
            for j in positions(valid):
                r = (*prefix, *last[j])
                for middle in combinations(range(3, 8), 3):
                    first_six = (0, 1, 2, *middle)
                    if all(any(m >> r[k] & 1 for k in first_six) for m in masks):
                        yield r, first_six


def options(rows):
    variants = []
    for a in range(128):
        pool = {}
        for q in KS:
            # Use the other high bit for the exceptional combination. Test
            # representatives explicitly. No lower bound depends on this pool.
            x = a + q * 256 + 128 * (a == q)
            code = sum(1 << j for j, m in enumerate(rows) if m >> x & 1)
            pool[code] = x
        ordered = sorted(pool, key=lambda w: (-w.bit_count(), pool[w]))
        variants.append({key: pool[key] for key in ordered})
    need(all(len(x) == 8 for x in variants), "domain candidates")
    return variants


def requirements_for(choices, rows, locations, distance):
    constraints = []
    for mask in rows:
        hits = []
        d = distance
        for i in locations:
            good = [f"v{x}" for x in choices[i] if mask >> x & 1]
            if len(good) == len(choices[i]):
                d -= 1
            else:
                hits += good
        if d <= 0:
            continue
        if not hits:
            return None
        constraints.append(f"(assert ((_ at-least {d}) {' '.join(hits)}))")
    return constraints


def assign(rows, healthy, options_by_a, residues, order):
    if len(set(residues)) != len(residues):
        return None
    clauses = ["(set-logic QF_FD)", "(set-option :timeout 30000)"]
    choices = []
    for a in residues:
        choices.append(list(options_by_a[a].values()))
        for x in choices[-1]:
            clauses.append(f"(declare-const v{x} Bool)")
        variables = " ".join(f"v{x}" for x in choices[-1])
        clauses.extend(
            [f"(assert (or {variables}))", f"(assert ((_ at-most 1) {variables}))"]
        )
    for family, steps, d in (
        (healthy, range(3), 1),
        (rows, range(8), 2),
        (rows, order, 1),
    ):
        extra = requirements_for(choices, family, steps, d)
        if extra is None:
            return None
        clauses += extra
    src = "\n".join(clauses) + "\n(check-sat)\n(get-model)\n"
    task = subprocess.run(
        ["z3", "-in"],
        input=src,
        capture_output=True,
        text=True,
        check=False,
        timeout=180,
    )
    if task.stdout.startswith("unsat"):
        return None
    need(
        task.returncode == 0 and task.stdout.startswith("sat"), "no assignment produced"
    )
    picks = list(
        map(int, re.findall(r"\(define-fun v(\d+) \(\) Bool\s+true\)", task.stdout))
    )
    need(len(picks) == 8, "address count")
    positions = (*order, *(j for j in range(8) if j not in order))
    chosen = [next(x for x in picks if x in choices[i]) for i in positions]
    for masks, length, d in ((healthy, 3, 1), (rows, 6, 1), (rows, 8, 2)):
        chosen_mask = sum(1 << x for x in chosen[:length])
        need(
            all((m & chosen_mask).bit_count() >= d for m in masks), "assignment failed"
        )
    return chosen


def finish(rows, packing, variants, first):
    chosen = sum(1 << x for x in first)
    remaining = sum(
        1 << i for i, mask in enumerate(rows) if (mask & chosen).bit_count() < 3
    )
    blocks = []
    for pool in packing:
        choices = {}
        for residue in positions(pool):
            for mask, x in variants[residue].items():
                if x not in first:
                    choices.setdefault(mask & remaining, x)
        eligible = {}
        for m in sorted(choices, key=int.bit_count, reverse=True):
            if not any((prior & m) == m for prior in eligible):
                eligible[m] = choices[m]
        blocks.append(eligible)
    blocks.sort(key=len)
    final = sorted(blocks[3])
    index = [
        sum(1 << i for i, m in enumerate(final) if m >> j & 1) for j in range(len(rows))
    ]
    for a, b, c in product(*(list(pool) for pool in blocks[:3])):
        valid = (1 << len(final)) - 1
        for j in positions(remaining & ~(a | b | c)):
            valid &= index[j]
            if not valid:
                break
        if valid:
            d = final[bits.first(valid)]
            return [block[m] for block, m in zip(blocks, (a, b, c, d), strict=True)]
    return None


def search():
    images = [fixed.data(k) for k in range(4)]
    rows, healthy = requirements(images)
    packing = fixed.requirements(
        images, json.loads((fixed.HERE / "fixed.json").read_bytes())["disjoint"]
    )
    variants = options(rows)
    for residues, order in reduce_schedules(rows, healthy, packing):
        first = assign(rows, healthy, variants, residues, order)
        if first:
            more = finish(rows, packing, variants, first)
            if more:
                tests = first + more
                for distance, size in fixed_sizes():
                    fixed.histogram(images, tests[:size], distance)
                return tests
    raise ValueError("no extension in this search pool")


def fixed_sizes():
    return ((1, 6), (2, 8), (3, 12))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--export", type=Path, help="new JSON file for a second valid solution"
    )
    args = ap.parse_args()
    print(subprocess.check_output(["z3", "--version"], text=True).strip())
    result = search()
    print(result)
    if args.export:
        with args.export.open("x") as dest:
            dest.write(json.dumps(result) + "\n")
    else:
        need(
            tuple(result) == sequence.INPUTS,
            "valid alternative, use --export to retain it",
        )
