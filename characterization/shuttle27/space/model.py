"""Screen an anonymized drawing. No capacity, relocation or procurement authority."""

import argparse
import csv
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

from bench.lineage.outline import templates
from manufacturing.records import digest, formatted, require

from .. import inputs

HERE = Path(__file__).resolve().parent
MAP = "625ea76a28a92faeb9c769ffcde71893171e5c0eeb9b1ab6da560d852615f0a2"
PAGE = "bcfe9fd8519366b4b0de9b4ea4aa15ea760e036470c809149cdbd9370d18c490"
PRICES = "abcb05efc2dfc61d110bd561feecff5c806643a6123e894a8046909439a76ec6"
SIZES = ("1x1", "1x2", "2x2")
GRID = frozenset((x, y) for x in range(16) for y in range(24))
# The two fixed entries in modules.yaml are logical mux 0, blocks 0 and 1.
FIXED = frozenset({(7, 11), (7, 10)})
MISSING = {2, 5, 8, 10}
# Rulers of the rendered map, in drawing units times 1000. Treat the drawing
# as a cell index, not a placed design or an absolute die coordinate system.
X = [459360 + 219360 * i + 86400 * (i >= 8) for i in range(16)]
Y = [472260 + 396900 * (i // 2) + 238140 * (i % 2) for i in range(24)]
WIDTH = {202080: 1, 419520: 2, 854400: 4, 1289280: 6}
HEIGHT = {154980: 1, 313740: 2}
OUTPUT = HERE / "screen.json"


def pinned(path, key):
    data = path.read_bytes()
    require(digest(data) == key, "changed " + path.name)
    return data


def unpack(text, status):
    """Cover each of the 384 positions exactly once using only visible marks."""
    grid = {}
    dims = Counter()
    for row in csv.reader(text.splitlines()[1:]):
        require(len(row) == 5 and row[4] in ("F", "R", "U"), "invalid row")
        u, v, w, h = map(int, row[:4])
        require(u in X and v in Y and w in WIDTH and h in HEIGHT, "unknown footprint")
        x, y = X.index(u), Y.index(v)
        nx, ny = WIDTH[w], HEIGHT[h]
        flag = row[4]
        require(nx * ny == 1 or flag == "U", "multi-tile placeholder")
        require(
            x + nx <= 16 and y + ny <= 24 and (x // 8 == (x + nx - 1) // 8),
            "drawing limit",
        )
        require(ny == 1 or Y[y + 1] - Y[y] == 158760, "crossed mux row")
        dims[f"{nx}x{ny}"] += 1
        for a in range(x, x + nx):
            for b in range(y, y + ny):
                require((a, b) not in grid, "overlap")
                grid[a, b] = flag
    require(grid.keys() == GRID and len(grid) == status["total"], "incomplete map")
    require(
        sum(v == "F" for v in grid.values()) == status["available"]
        and status["available"] + status["allocated"] == len(grid),
        "wrong capacity",
    )
    return grid, dict(dims)


def branch(x, y):
    return 4 * (min(abs(y - 11), abs(y - 12)) // 2) + 2 * (x >= 8) + (y >= 12)


def anchors(sites, name):
    """Map every allowed digital anchor to its unordered footprint."""
    w, h = map(int, name.split("x"))
    result = {}
    for x, y in sites:
        if branch(x, y) in MISSING:
            continue
        sx = 1 if x < 8 else -1
        sy = 1 if y % 2 else -1
        cells = frozenset((x + i * sx, y + j * sy) for i in range(w) for j in range(h))
        if cells <= sites and len({a // 8 for a, b in cells}) == 1:
            result[x, y] = cells
    return result


def orient(grid, xflip, yflip):
    return {
        (15 - x if xflip else x, 23 - y if yflip else y): value
        for (x, y), value in grid.items()
    }


def masks(grid):
    ordinary = GRID - FIXED
    free = {p for p in ordinary if grid[p] == "F" and branch(*p) not in MISSING}
    movable = {p for p in ordinary if grid[p] == "R" and branch(*p) not in MISSING}
    return free, movable


def pack(grid, name, number):
    """Deduplicate footprints while preserving alternative selector branches."""
    require(name in SIZES and number in (1, 2), "unsupported request")
    free, movable = masks(grid)
    possibilities = anchors(free | movable, name)
    fixed_fit = set()
    relaxed_fit = set()
    best = None
    for candidates in combinations(sorted(possibilities), number):
        if len({branch(*a) for a in candidates}) != number:
            continue
        blocks = frozenset(possibilities[a] for a in candidates)
        cells = frozenset().union(*blocks)
        if len(blocks) != number or len(cells) != sum(map(len, blocks)):
            continue
        displaced = sorted(cells & movable)
        open_slots = sorted(free - cells)
        if len(displaced) > len(open_slots):
            continue
        if not displaced:
            fixed_fit.add(blocks)
        relaxed_fit.add(blocks)
        candidate = (
            len(displaced),
            candidates,
            displaced,
            open_slots[: len(displaced)],
        )
        if best is None or candidate < best:
            best = candidate
    witness = None
    if best is not None:
        count, locations, left, right = best
        witness = {
            "anchors": locations,
            "branches": [branch(*a) for a in locations],
            "reserved_moves": list(zip(left, right, strict=True)),
        }
    return {
        "fixed_footprints": len(fixed_fit),
        "conditional_footprints": len(relaxed_fit),
        "minimum_moves": None if best is None else count,
        "example": witness,
    }


def cart(page):
    book = json.loads(pinned(HERE.parents[1] / "ihp-prices.json", PRICES))
    costs = {(i["tiles"], i["kits"], i["category"]): i for i in book["observations"]}
    for item in page["spot_checks_eur"]:
        require(
            costs[item["tiles"], item["kits"], item["tier"]]["total"] == item["total"],
            "different price",
        )
    estimates = {}
    for name in SIZES:
        w, h = map(int, name.split("x"))
        for count in (1, 2):
            record = costs[count * w * h, 3, "Academic/industry"]
            require(
                record["tile"] == count * w * h * 80
                and record["total"] == record["tile"] + 900 + 45,
                "different basket",
            )
            estimates[f"{count}*{name}"] = record["total"]
    return estimates


def read():
    page = json.loads(pinned(HERE / "page.json", PAGE))
    grid, dim = unpack(pinned(HERE / "map.csv", MAP).decode("ascii"), page)
    require(
        page["approved"] is page["physical"] is page["real_assignment"] is False
        and page["decision"] == "HOLD",
        "authority",
    )
    return page, grid, dim


def calculate():
    page, grid, dims = read()
    templates.verify()
    template_manifest = json.loads(templates.RECORD.read_bytes())
    names = {e[1] for e in template_manifest["entries"] if e[0] == "100644"}
    defs = sorted(
        n.removeprefix("tt_block_").removesuffix("_pgvdd.def")
        for n in names
        if n.endswith("_pgvdd.def")
    )
    require(
        set(SIZES) <= set(defs) and [n for n in defs if n.endswith("x1")] == ["1x1"],
        "different single-row floorplans",
    )
    require(
        inputs.snapshot()["repositories"]["tools"][1] == templates.REV,
        "different support tools",
    )
    cases = {}
    for x in (False, True):
        for y in (False, True):
            screen = orient(grid, x, y)
            key = (
                ("reverse" if x else "direct")
                + "-x-"
                + ("reverse" if y else "direct")
                + "-y"
            )
            free, movable = masks(screen)
            scenarios = {f"{n}*{s}": pack(screen, s, n) for s in SIZES for n in (1, 2)}
            cases[key] = {
                "eligible_free": len(free),
                "eligible_reserved_if_movable": len(movable),
                "fixed_sites_marked_other": all(screen[q] == "U" for q in FIXED),
                "results": scenarios,
            }
    return {
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "recommended_spend_eur": 0,
        "source": page,
        "map_sha256": MAP,
        "templates_sha256": templates.LOCK,
        "digital_pgvdd_templates": defs,
        "positions": dict(Counter(grid.values())),
        "shapes": dims,
        "free_drawing_rows": sorted(
            {y for (x, y), mark in grid.items() if mark == "F"}
        ),
        "assumed_combined_three_kit_cost_eur": cart(page),
        "orientations": cases,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    obj = calculate()
    raw = formatted(obj)
    if args.record:
        with OUTPUT.open("xb") as f:
            f.write(raw)
    require(raw == OUTPUT.read_bytes(), "different capacity findings")
    print("Marks", obj["positions"], "free drawing rows", obj["free_drawing_rows"])
    for key, config in obj["orientations"].items():
        print(
            key,
            config["eligible_reserved_if_movable"],
            {
                k: (
                    v["fixed_footprints"],
                    v["conditional_footprints"],
                    v["minimum_moves"],
                )
                for k, v in config["results"].items()
            },
        )
    print("Drawing only. No reservation or physical qualification. HOLD")


if __name__ == "__main__":
    main()
