"""Exact site loss certificates for the December 24 reflected IHP mock panel.

An anchor's cell and its horizontal reflection form one resource. Removing
either cell disables the resource. Counts below are for the displayed grid.
"""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import layout as grid
from .. import panel

HERE = Path(__file__).resolve().parent
REGISTERED = "3b40e303f1e993a2c9bae03401181f1e6b4d8c63"
FREE = "dd1d792a326695fb345a881dfd09103c60548f6c6263c89cdaa3dfb040ddbc16"
SOURCE = "fae2a586ac195f66f01f7f58950834cee915171c4f6410d688bf72d069e19ddf"
PLAN = "c450e01a342bda3b43af682be78832c06a7e51b77ef315237b697085821f7780"
HISTORICAL = "73ee85b216df5b258818d6c47f979b5ff3204c77"
REV = "0fe4b89f402e328bfa6e96f3116ce06ccfb6ebec"
ADDRESSES = (420, 484, 544, 608, 672, 736, 291, 355)
SIZES = (1, 1, 1, 1, 1, 1, 2, 2)
TYPES = ("1x1", "1x2", "2x2")
REPORT = HERE / "certificate.json"


def snapshot():
    for name, sha in [("free.csv", FREE), ("snapshot.json", SOURCE), ("plan.md", PLAN)]:
        require(digest((HERE / name).read_bytes()) == sha, "modified " + name)
    page = json.loads((HERE / "snapshot.json").read_bytes())
    require(
        page["decision"] == "HOLD"
        and all(
            page[k] is False for k in ("physical", "assigned", "approved", "quotation")
        ),
        "not an assignment",
    )
    require(
        page["previous"] == HISTORICAL == panel.s.CARRIER
        and page["head"] == REV
        and page["outside_projects"] == []
        and page["behind"] == 0,
        "version comparison",
    )
    for n, area, kits, shipping, amount, _ in page["prices"]:
        require(
            area == 80 * n
            and kits == 900
            and shipping == 45
            and area + kits + shipping == amount,
            "arithmetic",
        )
    old, full = grid.read()
    require(
        page["reference_locations_drawing_units_x1000"]
        == [[m["x"], m["y"]] for m in old["fixed_controls"]],
        "map orientation",
    )
    with (HERE / "free.csv").open() as f:
        header, *items = csv.reader(f)
    require(header == ["x_nm", "y_nm", "width_nm", "height_nm"], "coordinate schema")
    sites = set()
    for row in items:
        x, y, w, h = map(int, row)
        require((w, h) == (202080, 154980), "size")
        sites.add((grid.X.index(x), 27 - grid.Y.index(y)))
    require(
        len(sites) == len(items) == page["capacity"]["tiles"][2]
        and sites <= {p for p, v in full.items() if v == "F"}
        and not sites & grid.SYSTEM,
        "unexpected occupied or duplicate sites",
    )
    return sites


def groups(free):
    """One mirror pair per open, addressable singleton on both halves."""
    choices = grid.fits(free, "1x1")
    buckets = defaultdict(set)
    for left, right in grid.reflected(choices):
        branch, block = grid.selector(left)
        require(grid.selector(right) == (branch + 2, block), "paired branch identity")
        buckets[branch].add(left)
    return dict(buckets)


def coordinate(addr):
    (pt,) = [p for p in grid.GRID if grid.selector(p) == divmod(addr, 32)]
    return pt


def availability(free, selection=ADDRESSES):
    return [
        a
        for a, side in zip(selection, SIZES, strict=True)
        if coordinate(a) not in grid.fits(free, f"{side}x{side}")
    ]


def candidate(free, large=True):
    """Choose a witness after losses. All six singletons run on distinct branches."""
    singles = grid.fits(free, "1x1")
    boxes = grid.fits(free, "2x2") if large else {}
    square_options = grid.reflected(boxes) if large else [(None, None)]
    for left, right in square_options:
        occupied = boxes[left] | boxes[right] if large else set()
        forbidden = {grid.selector(p)[0] for p in (left, right)} if large else set()
        candidates = defaultdict(list)
        for a, b in grid.reflected(singles):
            key = grid.selector(a)[0]
            if key not in forbidden and not occupied.intersection((a, b)):
                candidates[key].append((grid.address(a), grid.address(b)))
        if len(candidates) < 3:
            continue
        small = [candidates[k][0] for k in sorted(candidates)[:3]]
        witness = [("1x1", pair) for pair in small]
        if large:
            witness.append(("2x2", (grid.address(left), grid.address(right))))
        require(
            grid.verify_example({"1x1": singles, "2x2": boxes}, witness)
            == (14 if large else 6),
            "invalid placement",
        )
        return [a for _, pair in witness for a in pair]
    return None


def disjoint(free, kind):
    """Produce an equal-size disjoint list and a blocking list by scanning left to right."""
    placements = grid.fits(free, kind)
    masks = {placements[p] | placements[q] for p, q in grid.reflected(placements)}
    picked = []
    used = set()
    lost = set()
    for box in sorted(
        masks, key=lambda b: (min(y for x, y in b), min(x for x, y in b))
    ):
        if box & used:
            continue
        used.update(box)
        picked.append(sorted(box))
        # In each independent strip, the rightmost left-side column
        # of a chosen box also meets the next overlapping interval.
        last = max(x for x, y in box if x < 10)
        lost.add(min(p for p in box if p[0] == last))
    require(
        all(b & lost for b in masks) and len(lost) == len(picked),
        "packing / blocking gap",
    )
    return {"minimum_loss": len(lost), "disjoint": picked, "blocking": sorted(lost)}


def contingency(free, square):
    by_branch = groups(free)
    all_slots = sum(map(len, by_branch.values()))
    two_largest = sorted(by_branch, key=lambda k: (-len(by_branch[k]), k))[:2]
    lost = set().union(
        *(pairs for k, pairs in by_branch.items() if k not in two_largest)
    )
    require(not candidate(free - lost, False), "three single pairs still fit")
    six = {
        "minimum_loss": all_slots - sum(len(by_branch[k]) for k in two_largest),
        "blocking": sorted(lost),
        "capacity": {str(k): len(v) for k, v in by_branch.items()},
    }
    require(six["minimum_loss"] == len(lost), "minimum loss count")
    anchors = grid.fits(free, "2x2")
    margins = Counter()
    for a, b in grid.reflected(anchors):
        occupied = anchors[a] | anchors[b]
        # Conditional on keeping this square, how many more losses are
        # needed to leave at most two other usable branch pairs?
        residual = groups(free - occupied)
        residual.pop(grid.selector(a)[0], None)
        costs = sorted([len(v) for v in residual.values()])
        margins[sum(costs[:-2])] += 1
    require(
        margins and min(margins) >= square["minimum_loss"],
        "mixed lower bound not certified",
    )
    blocked = set(square["blocking"])
    require(not candidate(free - blocked), "mixed upper bound not certified")
    eight = {
        "minimum_loss": square["minimum_loss"],
        "blocking": sorted(blocked),
        "square_conditional_losses": {str(k): v for k, v in sorted(margins.items())},
    }
    return six, eight


def report():
    free = snapshot()
    anchors = {s: grid.fits(free, s) for s in grid.TYPES}
    old = {k for k, value in grid.read()[1].items() if value == "F"}
    require(availability(free, panel.ADDRESSES) == [417], "changed historical mismatch")
    require(not availability(free), "new witness missing a site")
    required = grid.pack(anchors["1x1"], anchors["2x2"])
    chosen = required["combined_example"]
    eight = [k for pair in [*chosen["small"], chosen["large"]] for k in pair]
    require(eight == candidate(free) == list(ADDRESSES), "different first choice")
    require(
        all(
            first // 32 == last // 32
            for first, last in zip(panel.ADDRESSES, eight, strict=True)
        ),
        "moved mux branch",
    )
    bounds = {t: disjoint(free, t) for t in TYPES}
    bounds["six"], bounds["eight"] = contingency(free, bounds["2x2"])
    return {
        "schema": "sv-placement-loss-1",
        "commit": REGISTERED,
        "plan": PLAN,
        "free": FREE,
        "snapshot": SOURCE,
        "decision": "HOLD",
        "assigned": False,
        "submitted": False,
        "physical": False,
        "approved": False,
        "counts": {k: grid.count(v) for k, v in anchors.items()},
        "mirrors": required,
        "lost": sorted(old - free),
        "panel": eight,
        "invalidated": availability(free, panel.ADDRESSES),
        "bounds": bounds,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    r = report()
    if args.record:
        with REPORT.open("xb") as out:
            out.write(formatted(r))
    require(formatted(r) == REPORT.read_bytes(), "different certificate")
    print(r["counts"])
    print(r["mirrors"])
    print({k: v["minimum_loss"] for k, v in r["bounds"].items()})
    print(r["bounds"]["eight"]["square_conditional_losses"])
    print(digest(formatted(r)))
