"""Check every menu by bounding site loss and exhibiting actual blocking tiles.

No import of the menu optimizer. Decode the dated CSV with the independent
reader of the earlier assignment trial. Every tester uses physical site IDs.
"""

import json
from collections import Counter
from hashlib import sha256
from itertools import combinations, permutations
from math import prod
from pathlib import Path

from ..verify import check, decode, fits

ROOT = Path(__file__).resolve().parent
PIN = "94df709039065fc24dbfc91839151ff607b764dc13ac1e578e47d8487df20f57"
REV = "a73fd6feaad46948f0e50f207ecdab18a860ce7b"
CSV = "4af00c49224b6378634380f09afba04bf9d7cc7a671ca0826e8ebbaf2ed0c45b"
FIRST = (420, 484, 544, 608, 800, 864, 674, 738)


def geometry():
    free = decode("free.csv", CSV)
    _, small = fits(free, 1, 1)
    _, large = fits(free, 2, 2)
    branch = {}
    for a, cells in small.items():
        branch.setdefault(a // 32, {})[a] = cells
    check(
        len(small) == 80 and len(large) == 54 and len(branch) == 5, "candidate counts"
    )
    # Connect square footprints by shared cells, ignoring address aliases.
    pool = set(large.values())
    strips = []
    while pool:
        strip = {pool.pop()}
        while True:
            cells = set().union(*strip)
            next_batch = {v for v in pool if v & cells}
            if not next_batch:
                break
            strip.update(next_batch)
            pool.difference_update(next_batch)
        strips.append(strip)
    strips.sort(key=lambda strip: min(set().union(*strip)))
    check(list(map(len, strips)) == [9, 9, 9], "unrecognized strips")
    return set(free.values()), branch, large, strips


def dual(evidence, small, large, strips):
    supports = []
    attacks = []
    for strip, pack, cut in zip(
        strips, evidence["strip_packings"], evidence["strip_cuts"], strict=True
    ):
        check(
            len(pack) == len(cut) == 5
            and all(len(p) == 2 and p[1] - p[0] == 64 for p in pack),
            "witness sizes",
        )
        blocks = [large[p[0]] for p in pack]
        check(
            set(blocks) <= strip and len(set().union(*blocks)) == 40,
            "disjoint square witnesses",
        )
        check(
            len(set(cut)) == 5 and all(any(v in box for v in cut) for box in strip),
            "unhit square",
        )
        supports.append(set().union(*strip))
    check(all(a.isdisjoint(b) for a, b in combinations(supports, 2)), "coupled strips")
    for n in (1, 2, 3):
        attacks.extend(
            frozenset().union(*t) for t in combinations(evidence["strip_cuts"], n)
        )
    # Exhausting a ten-slot singleton branch can be cheaper than destroying
    # every square. Include its actual physical blockers as upper bounds.
    check(
        {int(k) for k in evidence["small_branch_cuts"]}
        == {k for k, v in small.items() if len(v) <= 14},
        "small branches",
    )
    for name, cut in evidence["small_branch_cuts"].items():
        check(set(cut) == set(small[int(name)]) and len(cut) == 10, "branch blockers")
        attacks.append(frozenset(cut))
    return supports, sorted(attacks, key=len)


def blocked(route, small, large, lost):
    for anchor, cells in large.items():
        if anchor // 32 != route[-1] or lost & cells:
            continue
        if all(
            any(pair.isdisjoint(lost | cells) for pair in small[b].values())
            for b in route[:3]
        ):
            return False
    return True


def covers(routes, small, large, strips, supports):
    # Any loss pattern of size <=14 gives a set of disabled strips and
    # at most one exhausted branch of reflected singletons. Keep a superset
    # of realizable patterns. Never rely on the converse.
    by_branch = {k: set().union(*v.values()) for k, v in small.items()}
    check(
        all(a.isdisjoint(b) for a, b in combinations(by_branch.values(), 2))
        and all(len(by_branch[k]) == 2 * len(v) for k, v in small.items()),
        "singleton independence",
    )
    vulnerable = [k for k, v in small.items() if len(v) <= 14]
    check(sum(sorted(map(len, small.values()))[:2]) > 14, "two depleted branches")
    usable = {k: [] for k in small}
    for k in usable:
        shapes = {v for a, v in large.items() if a // 32 == k}
        usable[k] = [j for j, strip in enumerate(strips) if strip <= shapes]
    overlaps = [
        {
            k: max(sum(bool(pair & box) for pair in v.values()) for box in strip)
            for k, v in small.items()
        }
        for strip in strips
    ]
    safe = [0] * len(routes)
    targets = []
    for budget in (4, 9, 14):
        for bits in range(1 << len(strips)):
            dead = {i for i in range(len(strips)) if bits >> i & 1}
            for depleted in [None, *vulnerable]:
                # Each entry is a lower bound on the number of lost sites
                # in a support disjoint from every other entry.
                terms = []
                if depleted is not None:
                    pts = by_branch[depleted]
                    if any(
                        i not in dead and all(box & pts for box in strip)
                        for i, strip in enumerate(strips)
                    ):
                        continue
                    terms.append((pts, len(small[depleted])))
                for i in sorted(dead):
                    if all(not cells & supports[i] for cells, _ in terms):
                        terms.append((supports[i], 5))
                if sum(n for _, n in terms) > budget:
                    continue
                remaining = {}
                for k, cells in by_branch.items():
                    elsewhere = sum(n for box, n in terms if not box & cells)
                    remaining[k] = (
                        0
                        if k == depleted
                        else max(1, len(small[k]) - budget + elsewhere)
                    )
                bit = 1 << len(targets)
                targets.append(budget)
                for q, row in enumerate(routes):
                    if any(
                        i not in dead
                        and all(remaining[k] > overlaps[i][k] for k in row[:3])
                        for i in usable[row[-1]]
                    ):
                        safe[q] |= bit
    return safe, {
        b: sum(1 << i for i, cost in enumerate(targets) if cost == b)
        for b in (4, 9, 14)
    }


def census(doc, routes, safe, targets, bad, attacks):
    home = tuple(v // 32 for v in FIRST[::2])
    pref = routes.index(home)
    winners = []
    for k, row in enumerate(doc["census"], 1):
        check(k == row["menu_size"] <= 3, "menu size")
        counts = Counter()
        kept = Counter()
        radii = Counter()
        for menu in combinations(range(len(routes)), k):
            mask = 0
            stop = (1 << len(attacks)) - 1
            for i in menu:
                mask |= safe[i]
                stop &= bad[i]
            check(stop != 0, "no physical upper bound")
            limit = len(attacks[(stop & -stop).bit_length() - 1]) - 1
            check(mask & targets[limit] == targets[limit], "survival gap")
            counts[str(limit)] += 1
            if pref in menu:
                kept[str(limit)] += 1
            if limit != 14:
                continue
            chosen = tuple(routes[i] for i in menu)
            differences = [{j for j, b in enumerate(v) if b != home[j]} for v in chosen]
            most = max(map(len, differences))
            if pref in menu:
                radii[str(most)] += 1
            winners.append(
                (k, pref not in menu, most, len(set().union(*differences)), chosen)
            )
        check(
            counts.total() == row["total"]
            and dict(counts) == row["by_guarantee"]
            and dict(kept) == row["with_preferred"]
            and dict(radii) == row["optimal_with_preferred_by_radius"],
            "incorrect menu counts",
        )
    check(len(doc["census"]) == 3 and winners, "incomplete census")
    size, missing, moves, active, labels = min(winners)
    check(
        doc["optimum"]
        == {
            "minimum": size,
            "includes_preferred": not missing,
            "radius": moves,
            "variable_roles": active,
            "routes": [list(r) for r in labels],
            "guarantee": 14,
        },
        "tie order",
    )
    return labels


def price(i, address):
    # Add contributions as a single mixed-radix integer. The low 80 bits
    # implement lexicographic tie breaking on all eight 10-bit addresses.
    pair = (address, address + 64)
    x, y = FIRST[2 * i : 2 * i + 2]
    cost = (x // 32 != address // 32) * 9 + int(x != address) + int(y != address + 64)
    cost = 81 * cost + sum(
        a != b
        for a, b in zip(
            f"{x:010b}{y:010b}", f"{address:010b}{address + 64:010b}", strict=True
        )
    )
    return (cost << 80) + (((pair[0] << 10) + pair[1]) << (20 * (3 - i)))


def remaining(small, large, lost, rows):
    count = 0
    active = set()
    answer = None
    for anchor, cells in large.items():
        if cells & lost:
            continue
        valid = {
            k: [a for a, box in v.items() if box.isdisjoint(lost | cells)]
            for k, v in small.items()
        }
        scores = {
            (k, i): min(price(i, a) for a in options)
            for k, options in valid.items()
            if options
            for i in range(3)
        }
        for route in rows:
            if route[-1] != anchor // 32 or not all(valid[j] for j in route[:3]):
                continue
            count += prod(len(valid[j]) for j in route[:3])
            active.add(route)
            score = price(3, anchor) + sum(
                scores[v, i] for i, v in enumerate(route[:3])
            )
            if answer is None or score < answer:
                answer = score
    result = {"panels": count, "assignments_left": len(active), "choice": None}
    if answer is not None:
        left = answer >> 80
        expensive, bits = divmod(left, 81)
        moved, changed = divmod(expensive, 9)
        codes = [(answer >> (10 * j)) & 1023 for j in reversed(range(8))]
        actual = set(large[codes[6]])
        for k in codes[:6:2]:
            actual.update(small[k // 32][k])
        check(len(actual) == 14 and not lost & actual, "invalid incumbent")
        result["choice"] = {
            "addresses": codes,
            "changed_pairs_of_branches": moved,
            "address_changes": changed,
            "bit_changes": bits,
            "sites": sorted(actual),
        }
    return result


def audit(doc):
    check(
        sha256((ROOT / "plan.md").read_bytes()).hexdigest() == PIN
        and doc["revision"] == REV,
        "registration",
    )
    for attr, file in (
        ("plan", "routes/plan.md"),
        ("map", "snapshot.json"),
        ("prior", "result.json"),
    ):
        check(
            doc[attr] == sha256((ROOT.parent / file).read_bytes()).hexdigest(),
            "source " + attr,
        )
    free, small, large, strips = geometry()
    supports, attacks = dual(doc["proof"], small, large, strips)
    routes = tuple(permutations(sorted(small), 4))
    safe, states = covers(routes, small, large, strips, supports)
    stops = [
        sum(
            1 << i
            for i, loss in enumerate(attacks)
            if blocked(route, small, large, loss)
        )
        for route in routes
    ]
    selected = census(doc, routes, safe, states, stops, attacks)
    raw = (ROOT.parent / "menu.json").read_bytes()
    check(
        sha256(raw).hexdigest()
        == "f31c4723a7ecf97e63355a87b9d1ca3261c84aa9d8c5ab780c30c7b356d04d52",
        "prior panels",
    )
    menu = json.loads(raw)
    ready = [list(FIRST), *menu["disjoint"]]

    def cleared(row):
        check(
            row["decision"] == "HOLD"
            and all(
                row[k] is False
                for k in ("submitted", "approved", "assigned", "physical")
            ),
            "unauthorized credit",
        )

    cleared(doc)
    check(
        set(doc["examples"])
        == {
            "no_loss",
            "preferred_lost",
            "inside_square",
            "previous_blocked",
            "two_lower_strips",
            "only_upper_route",
            "only_new_lower_route",
            "only_preferred",
            "all_blocked",
        },
        "examples",
    )
    for example in doc["examples"].values():
        cleared(example)
        lost = set(example["lost"])
        check(lost <= free and sorted(lost) == example["lost"], "withdrawals")
        policies = {
            "previous_branches": [(13, 17, 21, 9)],
            "preferred_branches": [(13, 17, 25, 21)],
            "three_routes": selected,
            "unrestricted": routes,
        }
        for label, allowed in policies.items():
            check(
                remaining(small, large, lost, allowed) == example[label],
                "wrong replacement",
            )
        survivors = []
        for codes in ready:
            required = set(large[codes[6]])
            for k in codes[:6:2]:
                required.update(small[k // 32][k])
            if required.isdisjoint(lost):
                survivors.append(codes)
        info = example["eleven_ready"]
        cleared(info)
        check(
            info["remaining"] == len(survivors)
            and info["evaluated"] == 11
            and info["withdrawals"] == sorted(lost)
            and info["chosen"]
            == min(
                survivors,
                default=None,
                key=lambda vector: sum(price(j, k) for j, k in enumerate(vector[::2])),
            )
            and example["fixed_preferred_survives"] is (list(FIRST) in survivors),
            "ready comparison",
        )
    return (
        len(routes),
        sum(row["total"] for row in doc["census"]),
        len(attacks),
        len(doc["examples"]),
    )


if __name__ == "__main__":
    data = json.loads((ROOT / "certificate.json").read_bytes())
    print("Assignments, menus, blocking sets, examples", audit(data))
    print(data["optimum"], "HOLD")
