"""Find a minimum menu of selector branch assignments with movable local slots."""

import argparse
import json
from collections import Counter
from itertools import combinations, permutations
from math import prod
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import menu, place

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "certificate.json"
PLAN = "94df709039065fc24dbfc91839151ff607b764dc13ac1e578e47d8487df20f57"
REV = "a73fd6feaad46948f0e50f207ecdab18a860ce7b"
BASE = (13, 17, 25, 21)
ADDRESSES = (420, 484, 544, 608, 800, 864, 674, 738)
SMALL = (9, 13)
BRANCHES = SMALL + (17, 21, 25)
TUPLES = tuple(permutations(BRANCHES, 4))
# Three strips. The middle and last permit the same square anchor branch.
BANDS = {9: 1, 13: 1, 17: 2, 21: 6, 25: 4}


def rank(group):
    # Each element of group is an ordered assignment to four block pairs.
    distance = max(sum(x != y for x, y in zip(a, BASE, strict=True)) for a in group)
    variable = sum(len(set(column)) > 1 for column in zip(*group, strict=True))
    return (len(group), int(BASE not in group), distance, variable, group)


def flags(entry):
    v = BANDS[entry[-1]]
    # Outside strip A, a route can omit either small branch, never both.
    if v != 1:
        if 9 not in entry:
            v |= 8
        if 13 not in entry:
            v |= 16
    return v


def threshold(mask):
    # A missing strip can never be used. Hit the remaining strips or
    # exhaust a small branch that every non-A assignment needs.
    return min(5 * (mask & 7).bit_count(), 15 if mask & 24 == 24 else 10)


def table():
    signatures = {q: flags(q) for q in TUPLES}
    best = None
    rows = []
    for k in (1, 2, 3):
        histogram = Counter()
        anchored = Counter()
        radius = Counter()
        for choice in combinations(TUPLES, k):
            mask = 0
            for entry in choice:
                mask |= signatures[entry]
            guarantee = threshold(mask) - 1
            histogram[guarantee] += 1
            if BASE in choice:
                anchored[guarantee] += 1
            if guarantee == 14:
                score = rank(choice)
                if BASE in choice:
                    radius[score[2]] += 1
                if best is None or score < best:
                    best = score

        def ordered(counts):
            return {str(i): counts[i] for i in sorted(counts)}

        rows.append(
            {
                "menu_size": k,
                "total": histogram.total(),
                "by_guarantee": ordered(histogram),
                "with_preferred": ordered(anchored),
                "optimal_with_preferred_by_radius": ordered(radius),
            }
        )
    require(best is not None, "no menu")
    return rows, best


def panels(free, losses, tuples):
    ids = {place.grid.address(p): p for p in free}
    require(
        all(type(v) is int and v in ids for v in losses)
        and len(set(losses)) == len(losses),
        "unknown or repeated tile",
    )
    require(
        tuples and all(v in TUPLES for v in tuples) and len(set(tuples)) == len(tuples),
        "assignment menu",
    )
    live = free - {ids[v] for v in losses}
    small = place.opportunities(live, "1x1")
    large = place.opportunities(live, "2x2")
    count = 0
    best = None
    surviving = 0
    for entry in tuples:
        moves = sum(x != y for x, y in zip(entry, BASE, strict=True))
        size = 0
        for square, box in large.get(entry[-1], {}).items():
            pools = [
                [p for p, slots in small.get(branch, {}).items() if not box & slots]
                for branch in entry[:3]
            ]
            if not all(pools):
                continue
            size += prod(map(len, pools))
            # Contributions are additive over the four labeled pairs.
            chosen = []
            for i, opts in enumerate(pools):
                z = ADDRESSES[2 * i]
                chosen.extend(
                    min(
                        opts,
                        key=lambda p, a=z: (
                            p[0] != a,
                            (p[0] ^ a).bit_count() + (p[1] ^ (a + 64)).bit_count(),
                            p,
                        ),
                    )
                )
            answer = tuple(chosen) + square
            changed = sum(x != a for x, a in zip(answer, ADDRESSES, strict=True))
            bits = sum(
                (x ^ a).bit_count() for x, a in zip(answer, ADDRESSES, strict=True)
            )
            candidate = (moves, changed, bits, answer)
            if best is None or candidate < best:
                best = candidate
        count += size
        surviving += int(size > 0)
    result = {"assignments_left": surviving, "panels": count, "choice": None}
    if best:
        m, c, b, labels = best
        place.check_choice(labels, live)
        result["choice"] = {
            "addresses": list(labels),
            "changed_pairs_of_branches": m,
            "address_changes": c,
            "bit_changes": b,
            "sites": sorted(menu.coverage(labels, live)),
        }
    return result


def witnesses(free):
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "study conditions")
    prior = menu.source()
    require(
        tuple(prior["maximin"]["selected"]) == ADDRESSES
        and tuple(prior["maximin"]["left"]) == BASE,
        "preferred route",
    )
    a = prior["proofs"]["9"]
    b = prior["proofs"]["21"]
    singles = place.opportunities(free, "1x1")
    squares = place.opportunities(free, "2x2")
    costs = [a["remove"], b["remove"][:5], b["remove"][5:]]
    packs = [a["disjoint_pairs"], b["disjoint_pairs"][:5], b["disjoint_pairs"][5:]]
    require(
        {k: len(v) for k, v in singles.items()}
        == {9: 10, 13: 10, 17: 20, 21: 20, 25: 20},
        "singleton capacities",
    )
    seen = set()
    for i, band in enumerate(packs):
        require(len(band) == len(costs[i]) == 5, "wrong cost")
        for pair in band:
            cells = squares[pair[0] // 32][tuple(pair)]
            require(not cells & seen, "overlapping witness")
            seen.update(cells)
    for branch, locations in squares.items():
        mask = 0
        for box in locations.values():
            values = {place.grid.address(p) for p in box}
            hits = [i for i, cost in enumerate(costs) if values.intersection(cost)]
            require(len(hits) == 1, "uncovered strip")
            mask |= 1 << hits[0]
        require(mask == BANDS[branch], "branch incidence")
    drain = {str(k): sorted(a for a, b in singles[k]) for k in SMALL}
    return {"strip_cuts": costs, "strip_packings": packs, "small_branch_cuts": drain}


def ready(losses):
    """Rank the prepared panels under this comparison's address rule."""
    table = menu.checked()

    def penalty(codes):
        # All eleven assignments have the same branch tuple.
        pairs = list(zip(codes, ADDRESSES, strict=True))
        return (
            sum(x != y for x, y in pairs),
            sum((x ^ y).bit_count() for x, y in pairs),
            tuple(codes),
        )

    ranked = {**table, "disjoint": sorted(table["disjoint"], key=penalty)}
    return menu.select(ranked, losses, include=True)


def evaluate(free, selected, losses):
    return {
        **place.HOLD,
        "lost": sorted(losses),
        "fixed_preferred_survives": not set(losses).intersection(
            menu.coverage(ADDRESSES, free)
        ),
        "previous_branches": panels(free, losses, (place.CURRENT,)),
        "preferred_branches": panels(free, losses, (BASE,)),
        "eleven_ready": ready(losses),
        "three_routes": panels(free, losses, selected),
        "unrestricted": panels(free, losses, TUPLES),
    }


def cases(w):
    a, b, c = w["strip_cuts"]
    nine = w["small_branch_cuts"]["9"]
    thirteen = w["small_branch_cuts"]["13"]
    return {
        "no_loss": [],
        "preferred_lost": [420],
        "inside_square": [545],
        "previous_blocked": a,
        "two_lower_strips": b + c,
        "only_upper_route": b + c + a[:4],
        "only_new_lower_route": thirteen + c[:4],
        "only_preferred": nine + b[:4],
        "all_blocked": a + b + c,
    }


def solve():
    free = place.free_grid()
    proof = witnesses(free)
    census, best = table()
    size, omitted, radius, moving, routes = best
    examples = {k: evaluate(free, routes, losses) for k, losses in cases(proof).items()}
    return {
        **place.HOLD,
        "plan": PLAN,
        "revision": REV,
        "map": place.SNAPSHOT,
        "prior": menu.PROOF,
        "proof": proof,
        "census": census,
        "optimum": {
            "minimum": size,
            "includes_preferred": not omitted,
            "radius": radius,
            "variable_roles": moving,
            "routes": [list(t) for t in routes],
            "guarantee": 14,
        },
        "examples": examples,
    }


def verify():
    doc = solve()
    require(OUTPUT.read_bytes() == formatted(doc), "changed assignment evidence")
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--lost", nargs="*", type=int)
    args = cli.parse_args()
    doc = verify()
    if args.lost is None:
        print(doc["census"], doc["optimum"], "HOLD")
    else:
        rows = tuple(map(tuple, doc["optimum"]["routes"]))
        print(json.dumps(evaluate(place.free_grid(), rows, args.lost), sort_keys=True))
