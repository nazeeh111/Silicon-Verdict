"""Recalculate local coverage from each coupon's archived KLayout coordinates."""

import argparse
from collections import Counter, defaultdict
from itertools import product

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from . import cap, coupon
from . import inputs as i

PINS = {
    "four": "c238a8ac46c4ef3842e36841e41b99fd8b5b62c899ae593b6bdcb1d396934ed9",
    "exchange4": "ce3cbb203e9d856d80419567d6614245c02c8c75fc54e5a02db03c7a7c58d1b6",
}
SOURCE = "9c9eecfb80a64c4fadaac853c81d39c34e35be30"
PREFIX = "audit/carrier27/carrier/reports/"
FOLDER = i.HERE / "records"
OUTPUT = FOLDER / "coverage.json"
SCOPE = (0, 0, i.W, i.H)


def load(mode, raw, fetch):
    folder = FOLDER / mode
    require(
        digest((folder / "carrier-fill.json").read_bytes()) == PINS[mode],
        "archive receipt",
    )
    entries, receipt = archives.read(
        "carrier-fill", ["coupon.json"], prefix=PREFIX, root=folder
    )
    m = receipt["manifest"]
    require(
        m["head_sha"] == SOURCE
        and m["files"]
        == {
            PREFIX + "coupon.json": digest(formatted(entries["coupon.json"])),
            "audit/carrier/reports/outline.json": "0ff35e2b6582f50f4cd50ea1fa7071d6229952c7be7f9422456bd1883935d735",
        },
        "archive scope",
    )
    if raw or fetch:
        archives.raw(receipt, "carrier-fill", fetch)
    return entries["coupon.json"], receipt["pin"]


def cells(box, extra=0):
    x, y, u, v = box
    return product(
        range((x - extra) // 5000, (u + extra) // 5000 + 1),
        range((y - extra) // 5000, (v + extra) // 5000 + 1),
    )


def distance_squared(a, b):
    return max(0, a[0] - b[2], b[0] - a[2]) ** 2 + max(0, a[1] - b[3], b[1] - a[3]) ** 2


def intersection(box, domain=SCOPE):
    a, b, u, v = box
    x, y, r, t = domain
    return max(0, min(u, r) - max(a, x)) * max(0, min(v, t) - max(b, y))


def index(boxes):
    lookup = defaultdict(list)
    for r in boxes:
        for cell in cells(r):
            lookup[cell].append(r)
    return lookup


def spacing(material, existing):
    # The enclosing halo on at least one shape reaches every bin where a
    # distance below 420 nm is possible. A shape can occur in several bins.
    other = defaultdict(list)
    for box in material:
        for cell in cells(box, 420):
            for wire in existing.get(cell, ()):
                require(distance_squared(box, wire) >= 420**2, "conductor clearance")
            for filled in other[cell]:
                require(distance_squared(box, filled) >= 420**2, "filler clearance")
        for cell in cells(box):
            other[cell].append(box)


def classify(rectangles, boost=False):
    groups = {k: [] for k in coupon.regions()}
    windows = coupon.regions()
    for x, y, u, v in rectangles:
        side = u - x
        require(
            all(type(q) is int for q in (x, y, u, v))
            and side == v - y
            and side in cap.SIDES,
            "unexpected geometry",
        )
        if boost:
            require(side == 1000 and x % 1420 == y % 1420 == 0, "boost lattice")
        candidates = [
            k for k, window in windows.items() if coupon.contains((x, y, u, v), window)
        ]
        require(
            len(candidates) == 1 and candidates[0] != "excluded",
            "frame or exclusion violation",
        )
        groups[candidates[0]].append((x, y, u, v))
    return groups


def assess(mode, record, rectangles):
    require(
        record["schema"] == "sv-carrier-fill-coupon-1"
        and record["assignment"] == mode
        and record["source"] == i.PIN
        and record["gds"] == i.GDS[mode]
        and record["physical"] is record["approved"] is record["integrated"] is False
        and record["sites"] == digest(formatted(i.positions()))
        and record["version"] == "KLayout 0.30.14"
        and formatted(record["windows"]) == formatted(coupon.regions()),
        "different experiment",
    )
    require(
        set(record["standard"]) == set(record["wires"]) == {"8", "10", "30", "50"},
        "metal inventory",
    )
    for boxes in record["standard"].values():
        require(
            all(
                not intersection(r, coupon.NEGATIVE)
                and any(coupon.contains(r, w) for w in coupon.regions().values())
                for r in boxes
            ),
            "unexpected nonmetal test geometry",
        )
    first = classify(record["standard"]["10"])
    final = classify(record["additional"], True)
    reference = cap.union(rectangles)
    drawing = index(rectangles)
    placements = {}
    require(first["empty"], "missing positive control")
    spacing(first["empty"] + final["empty"], {})
    require(
        record["wires"]["10"]["empty"] == record["wires"]["10"]["excluded"] == 0,
        "control already filled",
    )
    for m, b in i.SAMPLES:
        site = i.site(m, b)
        key = f"{m}/{b}"
        require(record["wires"]["10"][key] == reference, "different metal drawing")
        parts = [
            [coupon.local(r, site) for r in group[key]] for group in (first, final)
        ]
        before, added = parts
        spacing(before + added, drawing)
        areas = [sum(intersection(box) for box in cells) for cells in parts]
        total = reference + sum(areas)
        counts = Counter(r[2] - r[0] for r in before)
        placements[key] = {
            "origin": site[:2],
            "orientation": site[2],
            "standard_small": counts[1000],
            "standard_medium": counts[3500],
            "extra_small": len(added),
            "edge_crossings": sum(
                0 < intersection(z) < (z[2] - z[0]) ** 2 for z in before + added
            ),
            "drawing_nm2": reference,
            "with_standard_nm2": reference + areas[0],
            "added_nm2": areas[1],
            "final_nm2": total,
            "shortfall_nm2": cap.MINIMUM - total,
        }
    return {
        "empty_standard": len(first["empty"]),
        "empty_added": len(final["empty"]),
        "excluded": 0,
        "placements": placements,
        "standard_count": len(record["standard"]["10"]),
        "added_count": len(record["additional"]),
    }


def inventory(raw=False, fetch=False):
    i.snapshot()
    data = {
        "schema": "sv-square-coupons-1",
        "source": SOURCE,
        "physical": False,
        "approved": False,
        "integrated": False,
        "area_nm2": cap.AREA,
        "goal_nm2": cap.MINIMUM,
        "assignments": {},
    }
    for mode in i.MODES:
        obj, pin = load(mode, raw, fetch)
        report = assess(mode, obj, cap.wires(mode))
        data["assignments"][mode] = {**report, "archive": pin}
        for k, t in report["placements"].items():
            print(
                mode,
                k,
                t["orientation"],
                t["with_standard_nm2"],
                t["added_nm2"],
                t["final_nm2"],
                round(t["final_nm2"] * 100 / cap.AREA, 5),
                "%",
                t["edge_crossings"],
                "partial",
            )
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--raw", action="store_true")
    cfg = parser.parse_args()
    raw = formatted(inventory(cfg.raw, cfg.fetch))
    if cfg.record:
        require(cfg.fetch or cfg.raw, "verify the underlying archive first")
        with OUTPUT.open("xb") as f:
            f.write(raw)
    require(raw == OUTPUT.read_bytes(), "coverage changed")
    print("COVERAGE", digest(raw))
