"""Independent finite-menu proof using the direct coordinate reader."""

import json

from .verify import DISPLAY, ROOT, audit, check, decode, fits, read

PLAN = "3d8ba25f76c042ba7ebaf792b950c20a99a4b35ac1cc85e06743bb3fc88a282b"
REV = "333687fddea7c7e057eba1acd5a783f61c74c6ae"
RESULT = "d9fc3a5bf380d9e1f53c82cdfe9ee665bd18881f8bec19613b2ab5787539ef1e"


def geometry(panel, branches, small, boxes):
    check(len(panel) == 8 and all(type(v) is int for v in panel), "addresses")
    occupied = set()
    for k, branch in enumerate(branches):
        left, right = panel[2 * k : 2 * k + 2]
        pool = boxes if k == 3 else small
        check(
            left // 32 == branch and left + 64 == right and left in pool,
            "slot assignment",
        )
        check(not occupied.intersection(pool[left]), "overlap in panel")
        occupied.update(pool[left])
    check(len(occupied) == 14, "total area")
    return occupied


def verify(menu):
    result = json.loads(read("result.json", RESULT))
    _, selected = audit(result)
    read("bench-plan.md", PLAN)
    check(
        menu["preferred"] == selected
        and menu["placement"] == RESULT
        and menu["commit"] == REV
        and menu["plan"] == PLAN,
        "menu source",
    )
    check(
        all(menu[k] is False for k in ("physical", "submitted", "assigned", "approved"))
        and menu["decision"] == "HOLD",
        "authorization",
    )
    points = decode(
        "free.csv", json.loads(read("snapshot.json", DISPLAY))["free_sha256"]
    )
    _, small = fits(points, 1, 1)
    _, boxes = fits(points, 2, 2)
    fixed = result["maximin"]["left"]
    k = result["maximin"]["blocking_count"]
    check(
        menu["branches"] == fixed
        and menu["guaranteed_losses"] == k - 1
        and menu["minimum"] == len(menu["disjoint"]) == k,
        "loss guarantee",
    )
    rows = menu["disjoint"]
    panels = [geometry(p, fixed, small, boxes) for p in rows]
    used = set().union(*panels)
    check(len(used) == 14 * k, "menu collision")
    # With fewer than k panels the adversary can delete one cell per panel.
    # For exactly k panels, sharing any cell would save one deletion.
    essential = set().union(*(r for a, r in boxes.items() if a // 32 == fixed[-1]))
    check(
        sorted(essential) == menu["essential_square_sites"] and len(essential) == 8 * k,
        "square saturation",
    )
    collision = (
        geometry(selected, fixed, small, boxes) - boxes[selected[6]]
    ) & essential
    check(
        sorted(collision) == menu["conflicting_singleton_sites"]
        and collision
        and menu["minimum_with_preferred"] == k + 1,
        "extra panel bound",
    )
    # A ten-panel solution must replace at least the conflicting singleton
    # pair. Verify the best one-pair replacement relaxes no other constraint.
    alternatives = []
    for i in range(3):
        for key, area in small.items():
            if key // 32 != fixed[i] or area & essential:
                continue
            trial = selected.copy()
            trial[2 * i : 2 * i + 2] = [key, key + 64]
            if any(small[x] & essential for x in trial[:6:2]):
                continue
            geometry(trial, fixed, small, boxes)
            flips = sum(
                (a ^ b).bit_count() for a, b in zip(selected, trial, strict=True)
            )
            alternatives.append((flips, trial))
    check(min(alternatives)[1] == rows[0], "first panel edits")
    return panels


if __name__ == "__main__":
    choices = verify(json.loads((ROOT / "menu.json").read_bytes()))
    print(
        len(choices),
        "disjoint placements,",
        len(set.union(*choices)),
        "separate sites. One additional placement to retain the preferred panel. HOLD.",
    )
