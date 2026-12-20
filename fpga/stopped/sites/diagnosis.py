"""Find a common minimum challenge for two known images by exact set cover.

A requirement is the set of inputs which separate two response classes in
one image. Keep only nonempty sets, with multiplicity for greedy scoring.
Every proof of a tie compares the full eight arithmetic columns exactly.
"""

from collections import Counter
from functools import lru_cache
from itertools import combinations

from .check import MODES, need
from .transition import COUNT, FULL

LOW = int.from_bytes(b"\x01" * COUNT, "little")


def different(x, y):
    """One set bit for every input with different byte values."""
    need(len(x) == len(y) == COUNT, "column length")
    z = int.from_bytes(x, "little") ^ int.from_bytes(y, "little")
    z |= z >> 1
    z |= z >> 2
    z |= z >> 4
    scattered = (z & LOW).to_bytes(COUNT, "little")
    return sum(int.from_bytes(scattered[j::8], "little") << j for j in range(8))


def requirements(columns, plans):
    """Map full traces into classes and form weighted input sets for each goal."""
    need(len(set(columns)) == len(columns), "repeated column")

    @lru_cache(None)
    def distinguish(i, j):
        return different(columns[i], columns[j])

    classes = {}
    detect = Counter()
    diagnose = Counter()
    for mode in MODES:
        entries = plans[mode]
        need(len(entries) == 43, "one null, 41 targets and a negative control")
        groups = {}
        for case, ids in enumerate(entries[:-1]):
            key = tuple(ids[:8])
            need(
                len(key) == 8 and all(0 <= x < len(columns) for x in key),
                "arithmetic indices",
            )
            groups.setdefault(key, []).append(case)
        classes[mode] = list(groups.values())
        for a, b in combinations(groups, 2):
            mask = 0
            for l, r in zip(a, b, strict=True):
                if l != r:
                    mask |= distinguish(min(l, r), max(l, r))
                if mask == FULL:
                    break
            need(mask != 0, "merged distinct classes")
            diagnose[mask] += 1
            if groups[a][0] == 0:
                detect[mask] += 1
    return classes, {"detect": detect, "diagnose": diagnose}


def first(mask):
    need(mask > 0, "empty choice")
    return (mask & -mask).bit_length() - 1


def smaller(masks):
    """Hitting any subset suffices to hit its supersets."""
    result = []
    for m in sorted(masks, key=lambda x: (x.bit_count(), first(x), x)):
        if not any(r & m == r for r in result):
            result.append(m)
    return result


def greedy(weights):
    """Bit-sliced integer addition gives the score at all 65,536 inputs."""
    rest = dict(weights)
    trace = []
    while rest:
        planes = [0] * sum(rest.values()).bit_length()
        for mask, score in rest.items():
            carry = 0
            for j, p in enumerate(planes):
                v = mask if (score >> j) & 1 else 0
                planes[j] = p ^ v ^ carry
                carry = (p & v) | ((p ^ v) & carry)
            need(not carry, "score overflow")
        candidates = FULL
        for layer in reversed(planes):
            if candidates & layer:
                candidates &= layer
        index = first(candidates)
        rem = {m: v for m, v in rest.items() if not m & (1 << index)}
        need(len(rem) < len(rest), "greedy stall")
        trace.append({"input": index, "remaining_pairs": sum(rem.values())})
        rest = rem
    return trace


def intersect(masks):
    state = FULL
    for m in masks:
        state &= m
        if not state:
            break
    return state


def split_choices(pivot, others):
    """Represent every coverage pattern on the chosen requirement once."""
    blocks = [(pivot, ())]
    for mask in others:
        fresh = []
        for points, miss in blocks:
            hit = points & mask
            if hit:
                fresh.append((hit, miss))
            if points != hit:
                fresh.append((points ^ hit, (*miss, mask)))
        blocks = fresh
    return sorted(
        ((first(points), miss) for points, miss in blocks),
        key=lambda x: (len(x[1]), x[0]),
    )


def optimize(weighted):
    need(weighted and all(m > 0 for m in weighted), "no obligations")
    core = smaller(weighted)
    greedy_trace = greedy(weighted)
    tested = []

    def solve(remaining, k):
        tested[-1]["subproblems"] += 1
        if not remaining:
            return ()
        if k == 1:
            mask = intersect(remaining)
            return (first(mask),) if mask else None
        for i, miss in split_choices(remaining[0], remaining[1:]):
            result = solve(miss, k - 1)
            if result is not None:
                return (i, *result)
        return None

    for cost in range(1, len(greedy_trace) + 1):
        tested.append({"budget": cost, "subproblems": 0})
        answer = solve(core, cost)
        if answer is not None:
            break
    need(answer and len(set(answer)) == len(answer) == cost, "search did not finish")
    selected = sum(1 << i for i in answer)
    need(all(selected & m for m in weighted), "invalid cover")
    return {
        "pairs": sum(weighted.values()),
        "distinct_requirements": len(weighted),
        "minimal_requirements": len(core),
        "tested": tested,
        "minimum": cost,
        "inputs": sorted(answer),
        "greedy": greedy_trace,
        "prefix": 1 + max(first(m) for m in weighted),
        "single_input_choices": intersect(weighted).bit_count(),
    }


def analyze(columns, plans):
    classes, objectives = requirements(columns, plans)
    results = {key: optimize(masks) for key, masks in objectives.items()}
    selected = set()
    for obj in results.values():
        selected.update(obj["inputs"])
        selected.update(step["input"] for step in obj["greedy"])
    samples = []
    for i in sorted(selected):
        readings = {
            mode: [
                bytes(columns[k][i] for k in row[:8]).hex() for row in plans[mode][:-1]
            ]
            for mode in MODES
        }
        samples.append({"index": i, "a": i % 256, "q": i // 256, "observed": readings})
    return {"classes": classes, "objectives": results, "examples": samples}
