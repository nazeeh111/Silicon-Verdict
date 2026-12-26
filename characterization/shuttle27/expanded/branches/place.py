"""Maximize site-loss tolerance conditional on the four branch assignments."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from itertools import permutations
from math import prod
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import layout as grid
from ..relocation import capacity as prior

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "result.json"
PLAN = "442f35b84adc77642839a1af40cd6948db844c829a80cf5e9dc6c7fe9beb106b"
SNAPSHOT = "705ccaaa74e3274c0c007fbf7cbb209cd9853b788ccc279ede2dc57979e320d7"
REV = "9a4b4d81ef510f3d9843a7f4f8c7cf2c114421ae"
OLD = prior.ADDRESSES
CURRENT = tuple(i // 32 for i in OLD[::2])
HOLD = {
    "physical": False,
    "submitted": False,
    "assigned": False,
    "approved": False,
    "decision": "HOLD",
}


def free_grid():
    require(digest((ROOT / "plan.md").read_bytes()) == PLAN, "different rule")
    raw = (ROOT / "snapshot.json").read_bytes()
    require(digest(raw) == SNAPSHOT, "different source")
    meta = json.loads(raw)
    require(
        meta["previous_free_sha256"] == prior.FREE
        and digest((ROOT / "free.csv").read_bytes()) == meta["free_sha256"],
        "different grid",
    )
    with (ROOT / "free.csv").open() as fp:
        header, *lines = csv.reader(fp)
    require(header == ["x_nm", "y_nm", "width_nm", "height_nm"], "columns")
    free = set()
    for line in lines:
        x, y, w, h = map(int, line)
        p = (grid.X.index(x), 27 - grid.Y.index(y))
        require(
            (w, h) == (202080, 154980) and p not in free | grid.SYSTEM,
            "duplicate or size",
        )
        grid.address(p)
        free.add(p)
    require(
        len(free) == meta["tiles"]["available"] and not prior.availability(free),
        "old witness",
    )
    return free


def opportunities(free, shape):
    allowed = grid.fits(free, shape)
    pairs = defaultdict(dict)
    for a, b in grid.reflected(allowed):
        x, y = map(grid.address, (a, b))
        require(x + 64 == y and not allowed[a] & allowed[b], "reflection")
        pairs[x // 32][x, y] = allowed[a] | allowed[b]
    return dict(pairs)


def loss_proof(squares):
    """Pack disjoint reflected boxes and hit every box with one site per packed box."""
    blocked = []
    packing = []
    used = set()
    for pair, box in sorted(
        squares.items(),
        key=lambda item: (min(y for _, y in item[1]), min(x for x, _ in item[1])),
    ):
        if used.isdisjoint(box):
            used.update(box)
            packing.append(list(pair))
            x = max(a for a, _ in box if a < 10)
            blocked.append(min((a, y) for a, y in box if a == x))
    require(
        all(set(blocked) & v for v in squares.values()),
        "blocking certificate incomplete",
    )
    return {"disjoint_pairs": packing, "remove": sorted(map(grid.address, blocked))}


def priority(addresses):
    return (
        sum(a // 32 != b // 32 for a, b in zip(OLD[::2], addresses[::2], strict=True)),
        sum(a != b for a, b in zip(OLD, addresses, strict=True)),
        sum((a ^ b).bit_count() for a, b in zip(OLD, addresses, strict=True)),
        tuple(addresses),
    )


def assignment(branches, singles, squares):
    total = 0
    possible = []
    floor = None
    for pair, box in squares.get(branches[-1], {}).items():
        # Once the square pair is fixed, different singleton branches
        # draw from disjoint physical cells. Rank each choice independently.
        options = [
            [ab for ab, area in singles.get(m, {}).items() if not area & box]
            for m in branches[:3]
        ]
        sizes = [len(v) for v in options]
        total += prod(sizes)
        floor = min(sizes + [floor]) if floor is not None else min(sizes)
        if all(options):
            chosen = []
            for n, pool in enumerate(options):
                previous = OLD[2 * n]
                chosen.extend(
                    min(
                        pool,
                        key=lambda x, p=previous: (
                            x[0] != p,
                            (x[0] ^ p).bit_count() + (x[1] ^ (p + 64)).bit_count(),
                            x,
                        ),
                    )
                )
            possible.append(priority(chosen + list(pair)))
    return total, floor, min(possible) if possible else None


def check_choice(addresses, free):
    tables = {k: grid.fits(free, k) for k in ("1x1", "2x2")}
    rows = [("2x2" if i == 6 else "1x1", addresses[i : i + 2]) for i in range(0, 8, 2)]
    require(grid.verify_example(tables, rows) == 14, "incorrect footprint")


def replace(free, branches, lost):
    by_id = {grid.address(p): p for p in free}
    require(
        len(lost) == len(set(lost))
        and all(type(x) is int and x in by_id for x in lost),
        "unknown or repeated loss",
    )
    remain = free - {by_id[x] for x in lost}
    n, _, choice = assignment(
        branches, opportunities(remain, "1x1"), opportunities(remain, "2x2")
    )
    result = dict(
        HOLD, branches=list(branches), lost=sorted(lost), choices=n, addresses=None
    )
    if choice:
        check_choice(choice[-1], remain)
        result["addresses"] = list(choice[-1])
    return result


def result():
    free = free_grid()
    earlier = prior.snapshot()
    small = opportunities(free, "1x1")
    large = opportunities(free, "2x2")
    require(
        small == opportunities(earlier, "1x1")
        and large == opportunities(earlier, "2x2"),
        "mirror inventory changed",
    )
    proofs = {i: loss_proof(large.get(i, {})) for i in small}
    rows = []
    ranks = []
    for branches in permutations(sorted(small), 4):
        ways, conditional, choice = assignment(branches, small, large)
        limit = len(proofs[branches[-1]]["remove"])
        # Fewer than limit losses leave a square pair and enough
        # disjoint singleton choices in each of the other three groups.
        require(
            limit == 0 or (conditional is not None and conditional >= limit),
            "lower / upper certificate gap",
        )
        row = {
            "left": list(branches),
            "choices": ways,
            "remaining_min": conditional,
            "blocking_count": limit,
        }
        if choice:
            ranks.append((-limit, *choice))
            row["closest"] = list(choice[-1])
        require(bool(ways) == bool(choice) == bool(limit), "feasibility")
        rows.append(row)
    best = min(ranks)
    selected = best[-1]
    check_choice(selected, free)
    baseline = next(r for r in rows if r["left"] == list(CURRENT))
    fits = {k: grid.fits(free, k) for k in prior.TYPES}
    summary = grid.pack(fits["1x1"], fits["2x2"])
    require(
        sum(r["choices"] for r in rows) == 6 * summary["combined_anchors"],
        "ordered vs unordered",
    )
    # Same three unrestricted questions as the earlier study.
    unrestricted = prior.disjoint(free, "2x2")
    _, all_roles = prior.contingency(free, unrestricted)
    return {
        **HOLD,
        "plan": PLAN,
        "revision": REV,
        "display": SNAPSHOT,
        "lost": sorted(map(grid.address, earlier - free)),
        "opened": sorted(map(grid.address, free - earlier)),
        "footprints": {k: grid.count(v)["footprints"] for k, v in fits.items()},
        "mirrored_counts": {k: summary[k] for k in ("six_anchors", "combined_anchors")},
        "proofs": {str(k): proofs[k] for k in sorted(proofs)},
        "assignments": rows,
        "blocking_histogram": dict(
            sorted(Counter(str(row["blocking_count"]) for row in rows).items())
        ),
        "previous_addresses": list(OLD),
        "previous_branches": baseline,
        "maximin": {
            "blocking_count": -best[0],
            "moved_pairs": best[1],
            "changed_addresses": best[2],
            "flipped_address_bits": best[3],
            "selected": list(selected),
            "left": [x // 32 for x in selected[::2]],
        },
        "movable_minimum_loss": all_roles["minimum_loss"],
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--branches", choices=("current", "best"))
    cli.add_argument("--lost", type=int, nargs="+")
    args = cli.parse_args()
    require(not args.lost or args.branches, "specify current or best")
    generated = result()
    if args.record:
        with OUTPUT.open("xb") as output:
            output.write(formatted(generated))
    require(formatted(generated) == OUTPUT.read_bytes(), "map certificate")
    if args.branches:
        which = "previous_branches" if args.branches == "current" else "maximin"
        print(
            json.dumps(replace(free_grid(), generated[which]["left"], args.lost or []))
        )
    else:
        for field in [
            "lost",
            "opened",
            "footprints",
            "blocking_histogram",
            "previous_branches",
            "maximin",
            "movable_minimum_loss",
        ]:
            print(field, generated[field])
        print("Unassigned mock-ups only. HOLD.")
