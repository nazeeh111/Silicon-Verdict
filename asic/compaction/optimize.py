"""An exact upper witness and a checkable refutation at one fewer acquisition."""

from argparse import ArgumentParser
from collections import defaultdict
from itertools import combinations

from manufacturing.records import digest, formatted, require

from . import incidence

REPORT = incidence.HERE / "schedules.json"


def lowest(x):
    require(x > 0, "empty set")
    return (x & -x).bit_length() - 1


def covered(masks, choices):
    bits = sum(1 << u for u in set(choices))
    return all(s & bits for s in masks.values())


def greedy(masks):
    """Parallel binary counters over all words, keeping the smallest maximizer."""
    selected = []
    remaining = list(masks.values())
    while remaining:
        counter = []
        for s in remaining:
            carry = s
            j = 0
            while carry:
                if j == len(counter):
                    counter.append(0)
                counter[j], carry = counter[j] ^ carry, counter[j] & carry
                j += 1
        winners = counter[-1]
        for column in reversed(counter[:-1]):
            if winners & column:
                winners &= column
        u = lowest(winners)
        selected.append(u)
        remaining = [v for v in remaining if not (v >> u) & 1]
    return selected


def antichain(masks):
    """Discard a constraint only when it contains another retained domain."""
    keep = {}
    for i in sorted(masks, key=lambda k: (masks[k].bit_count(), k)):
        domain = masks[i]
        if not any(s & domain == s for s in keep.values()):
            keep[i] = domain
    return keep


def incompatibility(masks):
    graph = {i: set() for i in masks}
    for i, j in combinations(masks, 2):
        if not masks[i] & masks[j]:
            graph[i].add(j)
            graph[j].add(i)
    return graph


def packing(graph, upper):
    """Find mutually incompatible obligations. Stop as soon as the cover proves equality."""
    best = []

    def expand(selected, active):
        nonlocal best
        if len(selected) > len(best):
            best = selected
        if len(best) == upper or len(selected) + len(active) <= len(best):
            return
        # A disjoint requirement set can use at most one vertex per color.
        colors = []
        ordered = sorted(active, key=lambda i: (-len(graph[i] & active), i))
        for i in ordered:
            for color in colors:
                if color.isdisjoint(graph[i]):
                    color.add(i)
                    break
            else:
                colors.append({i})
        if len(selected) + len(colors) <= len(best):
            return
        for i in ordered:
            if len(best) == upper or len(selected) + len(active) <= len(best):
                return
            expand([*selected, i], active & graph[i])
            active.remove(i)

    expand([], set(graph))
    return best


def visit(masks, disjoint, limit):
    """Assign obligations to at most limit commands.

    A used slot denotes every command satisfying its assigned obligations.
    A node splits on one necessary obligation. Children cover each intersecting
    slot in index order, then the single symmetry class of unused slots.
    On infeasibility, retain the split columns in depth-first order.
    """
    start = [masks[i] for i in disjoint]
    missing = [k for k in masks if k not in disjoint]
    proof = []

    def assign(boxes, left):
        new = len(boxes) < limit
        pool = []
        for i in left:
            domain = masks[i]
            overlaps = []
            for j, bitset in enumerate(boxes):
                s = domain & bitset
                if s == bitset:
                    break
                if s:
                    overlaps.append((j, s))
            else:
                pool.append(
                    (
                        len(overlaps),
                        max((s.bit_count() for _, s in overlaps), default=0),
                        i,
                        overlaps,
                    )
                )
                if not overlaps and not new:
                    proof.append(i)
                    return None
        if not pool:
            return sorted({lowest(s) for s in boxes})
        _, _, pivot, choices = min(pool)
        proof.append(pivot)
        todo = [i for _, _, i, _ in pool if i != pivot]
        for j, domain in choices:
            branch = assign([*boxes[:j], domain, *boxes[j + 1 :]], todo)
            if branch is not None:
                return branch
        if new:
            return assign([*boxes, masks[pivot]], todo)
        return None

    return assign(start, missing), proof


def solve(masks):
    require(masks and all(masks.values()), "empty requirement")
    first = sorted(set(map(lowest, masks.values())))
    loose = greedy(masks)
    minimal = antichain(masks)
    upper = min([first, loose, greedy(minimal)], key=lambda r: (len(r), sorted(r)))
    clique = packing(incompatibility(minimal), len(upper))
    why = []
    best = sorted(upper)
    for limit in range(len(clique), len(upper)):
        candidate, proof = visit(minimal, clique, limit)
        if candidate is not None:
            require(len(candidate) == limit, "overstated lower bound")
            best = candidate
            break
        why = proof
    require(covered(masks, best), "bad coverage")
    return {
        "required": len(masks),
        "minimal_domains": len(minimal),
        "deduplicated": first,
        "greedy": loose,
        "commands": best,
        "incompatible": clique,
        "proof": why,
    }


def study(table):
    result = defaultdict(list)
    for mode, launch, start, masks in incidence.cases(table):
        example = solve(masks)
        print(
            mode,
            launch,
            start,
            *[example[k] for k in ("required", "minimal_domains")],
            *[
                len(example[k])
                for k in ("deduplicated", "greedy", "commands", "incompatible", "proof")
            ],
            flush=True,
        )
        result[mode].append(dict(example, launch=launch, start=start))
    return {
        "scope": incidence.PLAN,
        "membership": incidence.PIN,
        "physical": False,
        "approved": False,
        "evidence": "combinational_gate_model",
        "cases": dict(result),
    }


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--issue", action="store_true")
    a = cli.parse_args()
    doc = study(incidence.read())
    body = formatted(doc)
    if a.issue:
        with REPORT.open("xb") as out:
            out.write(body)
    require(REPORT.read_bytes() == body, "recomputed cover differs")
    print("SCHEDULE", digest(body))
