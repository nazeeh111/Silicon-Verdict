"""Verify the proposals, the two-pool optimality witnesses and the joint area budget."""

import argparse
import csv
import json
from bisect import bisect_left
from collections import Counter, defaultdict
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import dual, tiny
from . import model as m

PIN = "ac5ebc9cd1c248646b9acd7bd5db61ccd617808398924f8d1a21028c845cd030"
LAYOUTS = {
    "four": ("four", 420, "four-3"),
    "exchange4": ("exchange4", 420, "exchange4-3"),
    "rim": ("four", 325, "rim-325"),
}


def ledger():
    raw = (m.RECORDS / "study.json").read_bytes()
    require(digest(raw) == PIN, "unrecognized geometry record")
    item = json.loads(raw)
    require(
        item["plan"] == digest((m.HERE / "plan.md").read_bytes())
        and item["cpp"] == digest(tiny.SOURCE.read_bytes()),
        "changed study or algorithm",
    )
    require(
        set(item["payload"]) | {"study.json"} == {p.name for p in m.RECORDS.iterdir()},
        "file inventory",
    )
    for name, pin in item["payload"].items():
        require(digest((m.RECORDS / name).read_bytes()) == pin, "changed " + name)
    return item


def union(boxes):
    """Sweep the actual conductor rectangles. Repeated instances can overlap."""
    events = defaultdict(list)
    for x, y, u, v in boxes:
        require(0 <= x < u <= 202080 and 0 <= y < v <= 154980, "conductor boundary")
        events[x].append(((y, v), 1))
        events[u].append(((y, v), -1))
    active = Counter()
    x0 = area = 0
    for x in sorted(events):
        covered = high = 0
        for lo, hi in sorted(active):
            covered += max(0, hi - max(high, lo))
            high = max(high, hi)
        area += covered * (x - x0)
        for interval, change in events[x]:
            active[interval] += change
            if active[interval] == 0:
                del active[interval]
        x0 = x
    require(not active, "sweep did not close")
    return area


def validate(boxes, wires, edge):
    """Independent bounds and Euclidean spacing check on a sorted sweep."""
    require(
        210 <= edge <= 420 and edge % 5 == 0 and boxes == sorted(set(boxes)), "outline"
    )
    for a, b, c, d in boxes:
        require(
            all(type(v) is int and v % 5 == 0 for v in (a, b, c, d))
            and min(a, b, 202080 - c, 154980 - d) >= edge
            and 1000 <= c - a <= 5000
            and 1000 <= d - b <= 5000,
            "off-grid, overrun or length",
        )
    require(all(i == j for i, j in dual.links(boxes, boxes)), "islands too close")
    starts = [a for a, _, _, _ in boxes]
    for w in wires:
        begin = bisect_left(starts, w[0] - 5420)
        end = bisect_left(starts, w[2] + 420)
        for i in range(begin, end):
            require(dual.apart(boxes[i], w), "island too close to conductor")
    return sum(map(dual.area, boxes))


def boxes(name):
    return m.read_boxes((m.RECORDS / (name + ".txt")).read_text())


def selected(mode, item=None, design=None):
    case, edge, path = LAYOUTS[mode]
    if item is None:
        item = ledger()
    if design is None:
        design = m.base(case)
    require(case == design.name, "wrong assignment")
    placements = boxes(path)
    cost = validate(placements, design.metal, edge)
    meta, streams = m.streams(design, placements, edge)
    require(
        cost + design.drawn == meta["M2_nm2"]
        and formatted(meta) == formatted(item["diagnostics"][mode])
        and meta["approved"] is meta["physical"] is meta["integrated"] is False
        and meta["decision"] == "HOLD",
        "different geometry or disposition",
    )
    return design, meta, streams


def prove_crossing(item, design, full):
    target = 10_961_425_440
    e0 = item["pools"]["last_pass_nm"]
    require(e0 == 320 and len(item["pools"]["margins"]) == 43, "pool scope")
    # A point in either pool at any later margin descends from a rectangle
    # at this margin. Shrinking an outer edge cannot change conflicts here.
    # Every start lies at least 1000 nm inside the opposite boundary and
    # every end at least 1000 nm beyond the near boundary.
    for edge in (e0, e0 + 5):
        idx = (edge - 210) // 5
        point = item["pools"]["margins"][idx]
        a, b, placed = m.mix(design, full, edge)
        for group in (a, b, placed):
            validate(group, design.metal, edge)
        with (m.RECORDS / f"certificate-{edge}.csv").open() as f:
            reader = csv.reader(f)
            require(
                next(reader) == ["first", "second", "charge_nm2"], "charge coordinates"
            )
            charges = [list(map(int, c)) for c in reader]
        optimum = design.drawn + dual.verify(a, b, placed, charges)
        require(
            edge == point["edge_nm"]
            and optimum == point["amount_nm2"]
            and (optimum >= target) == (edge == e0),
            "threshold certificate",
        )
    # Check the reported decision along the whole margin grid. When only
    # exterior edges move, a positive projected gap always has two interior
    # facing edges. Otherwise the two intervals intersect at every inset.
    for e, ref in zip(range(210, 421, 5), item["pools"]["margins"], strict=True):
        require(
            ref["edge_nm"] == e and (ref["amount_nm2"] >= target) == (e <= e0),
            "nonmonotonic table",
        )
    for name, edge in (("rim-320", 320), ("rim-325", 325), ("rim-330", 330)):
        test = boxes(name)
        end = design.drawn + validate(test, design.metal, edge)
        item_at = item["perimeter"][(edge - 320) // 5]
        require(
            end == item_at["area_nm2"]
            and edge == item_at["edge_nm"]
            and (end >= target) == (edge <= 325),
            "boundary result",
        )


def budget(a, b, record):
    require(
        record["decision"] == "HOLD"
        and record["integrated"] is record["approved"] is False,
        "authorization changed",
    )
    threshold = 2 * 202080 * 154980 * 35
    extra = 100 * sum(record["M2_nm2"].values()) - threshold
    require(extra == record["aggregate_surplus_nm2"] * 100, "wrong area")
    sizes = sorted([dual.area(r) for r in a + b], reverse=True)
    require(
        len(sizes) >= 2
        and record["worst_deletion_surplus_nm2"]
        == [extra // 100 - sum(sizes[:i]) for i in range(3)]
        and 100 * sizes[0] <= extra < 100 * sum(sizes[:2]),
        "deletion certificate",
    )
    for key, side in (
        ("extra_empty_nm2", 1),
        ("side_gap_nm", 154980),
        ("stack_gap_nm", 202080),
    ):
        limit = record[key]
        require(35 * side * limit <= extra < 35 * side * (limit + 1), "empty gap bound")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--out",
        type=Path,
        help="reconstruct diagnostic GDS copies into a fresh directory",
    )
    out = p.parse_args().out
    item = ledger()
    assemblies = {}
    for name in m.NAMES:
        entry = m.base(name)
        require(entry.drawn == union(entry.metal), "conductor union")
        prev = entry.start
        for i, record in enumerate(item["designs"][name]["rounds"], 1):
            placement = boxes(f"{name}-{i}")
            total = validate(placement, entry.metal, 420) + entry.drawn
            require(
                record["area_nm2"] == total
                and record["input"] == digest(m.text(prev).encode())
                and record["output"] == digest(m.text(placement).encode()),
                "search history",
            )
            prev = placement
        require(item["aggregate"]["M2_nm2"][name] == total, "total area")
        if name == "four":
            prove_crossing(item, entry, prev)
            assemblies["rim"] = selected("rim", item, entry)[2]["filler"]
        assemblies[name] = selected(name, item, entry)[2]["filler"]
    budget(boxes("four-3"), boxes("exchange4-3"), item["aggregate"])
    if out:
        out.mkdir(parents=True, exist_ok=False)
        for key, gds in assemblies.items():
            with (out / f"{key}-diagnostic.gds").open("xb") as f:
                f.write(gds)
    print(
        "Checked both 420 nm layouts, the two-pool cutoff, 325 nm candidate and joint deletion budget."
    )
    for key, gds in assemblies.items():
        print(key, digest(gds))
    print("Separate copies only. HOLD.")


if __name__ == "__main__":
    main()
