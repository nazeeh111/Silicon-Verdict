"""Separate proposal drift from instruction order and valid input permutations."""

from functools import lru_cache
from itertools import permutations, product

from .program import MODES, need


@lru_cache(None)
def renamings(p, mask):
    groups = [(2 * j, 2 * j + 1) for j in range(p)] + [(j + p,) for j in range(p, 3)]
    colors = [(len(term), (mask >> j) & 1) for j, term in enumerate(groups)]
    return tuple(
        sum(parts, ())
        for order in permutations(range(3))
        if all(colors[j] == colors[i] for j, i in enumerate(order))
        for parts in product(*(permutations(groups[i]) for i in order))
    )


def form(solution, names):
    """Retain signed AND edges, output order and phases. Drop instruction numbers."""
    nodes = [("input", i) for i in names]
    for a, b, k in solution["gates"]:
        term = (
            "xor" if k == 4 else "and",
            *sorted(((k & 1, nodes[a]), ((k >> 1) & 1, nodes[b]))),
        )
        need(term not in nodes, "duplicated subexpression")
        nodes.append(term)
    return tuple(
        (c & 1, nodes[c // 2] if c >= 0 else ("zero",)) for c in solution["roots"]
    )


def relation(p, mask, x, y):
    if x == y:
        return "same" if x else "both_miss"
    if not x or not y:
        return "availability"
    identity = tuple(range(3 + p))
    first = form(x, identity)
    if first == form(y, identity):
        return "instruction_order"
    if any(first == form(y, trial) for trial in renamings(p, mask)):
        return "permutation"
    return "other"


def compare(initial, repeat):
    totals = {}
    for k in MODES:
        results = [
            relation(p, m, initial[p, m, k], repeat[p, m, k])
            for p in range(4)
            for m in range(8)
        ]
        totals[k] = {name: results.count(name) for name in sorted(set(results))}
    return totals
