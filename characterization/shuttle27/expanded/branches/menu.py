"""A small menu of complete panels prepared before the loss list is known."""

import argparse
import json

from manufacturing.records import digest, formatted, require

from . import place

PROOF = "d9fc3a5bf380d9e1f53c82cdfe9ee665bd18881f8bec19613b2ab5787539ef1e"
PLAN = "3d8ba25f76c042ba7ebaf792b950c20a99a4b35ac1cc85e06743bb3fc88a282b"
REGISTERED = "333687fddea7c7e057eba1acd5a783f61c74c6ae"
FILE = place.ROOT / "menu.json"


def source():
    raw = place.OUTPUT.read_bytes()
    require(
        digest(raw) == PROOF
        and digest((place.ROOT / "bench-plan.md").read_bytes()) == PLAN,
        "missing or changed agreement",
    )
    return json.loads(raw)


def assignments():
    result = source()
    best = result["maximin"]
    pinned = best["selected"]
    a, b, c, d = best["left"]
    grid = place.free_grid()
    small = place.opportunities(grid, "1x1")
    large = place.opportunities(grid, "2x2")[d]
    limit = best["blocking_count"]
    # A list of 'limit' panels can attain the guarantee only if no
    # physical site occurs twice. The square pairs alone then consume
    # every physical site in the support, leaving none for singletons.
    square_support = set().union(*large.values())
    require(len(square_support) == limit * 8 and limit == 10, "square support size")
    available = {
        k: {p for p, v in small[k].items() if v.isdisjoint(square_support)}
        for k in (a, b, c)
    }
    require(all(len(v) == limit for v in available.values()), "residual choices")
    boxes = sorted(tuple(pair) for pair in result["proofs"][str(d)]["disjoint_pairs"])
    require(boxes[0] == tuple(pinned[-2:]), "first square")
    panels = []
    used = set()
    for square in boxes:
        slots = []
        for j, branch in enumerate((a, b, c)):
            old = pinned[2 * j]
            pair = min(
                available[branch],
                key=lambda t, r=old: (
                    t[0] != r,
                    (t[0] ^ r).bit_count() + (t[1] ^ (r + 64)).bit_count(),
                    t,
                ),
            )
            available[branch].remove(pair)
            slots.extend(pair)
        slots.extend(square)
        place.check_choice(slots, grid - used)
        used.update(large[square])
        for j, k in enumerate((a, b, c)):
            used.update(small[k][tuple(slots[2 * j : 2 * j + 2])])
        panels.append(slots)
    require(len(used) == limit * 14, "full panels overlap")
    collision = []
    for j, branch in enumerate((a, b, c)):
        area = small[branch][tuple(pinned[2 * j : 2 * j + 2])]
        collision.extend(place.grid.address(p) for p in area & square_support)
    require(collision, "joint lower bound incomplete")
    return {
        **place.HOLD,
        "commit": REGISTERED,
        "plan": PLAN,
        "placement": PROOF,
        "branches": best["left"],
        "preferred": pinned,
        "essential_square_sites": sorted(map(place.grid.address, square_support)),
        "conflicting_singleton_sites": sorted(collision),
        "guaranteed_losses": limit - 1,
        "minimum": limit,
        "minimum_with_preferred": limit + 1,
        "disjoint": panels,
    }


def coverage(panel, free):
    result = set()
    place.check_choice(panel, free)
    for address, size in zip(panel, place.prior.SIZES, strict=True):
        cells = place.grid.footprint(place.prior.coordinate(address), f"{size}x{size}")
        result.update(place.grid.address(c) for c in cells)
    require(len(result) == 14, "panel area")
    return result


def select(table, lost, include=False):
    free = place.free_grid()
    allowed = {place.grid.address(p) for p in free}
    require(
        len(set(lost)) == len(lost)
        and all(type(i) is int and i in allowed for i in lost),
        "unavailable or repeated withdrawal",
    )
    options = ([table["preferred"]] if include else []) + table["disjoint"]
    surviving = [p for p in options if coverage(p, free).isdisjoint(lost)]
    return {
        **place.HOLD,
        "withdrawals": sorted(lost),
        "evaluated": len(options),
        "remaining": len(surviving),
        "chosen": surviving[0] if surviving else None,
    }


def checked():
    expected = assignments()
    require(FILE.read_bytes() == formatted(expected), "wrong panel menu")
    return expected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--lost", type=int, nargs="*", default=[])
    parser.add_argument("--include-preferred", action="store_true")
    args = parser.parse_args()
    if args.record:
        with FILE.open("xb") as out:
            out.write(formatted(assignments()))
    print(json.dumps(select(checked(), args.lost, args.include_preferred)))
