"""Find and authenticate the existing five-cut power arrays in the bare GDS."""

from collections import Counter, defaultdict
from pathlib import Path
from struct import unpack

from manufacturing.density import stream
from manufacturing.panels.full_setback import inputs
from manufacturing.records import TOP, digest, require

HERE = Path(__file__).resolve().parent
REG = "c2ff4ae9fdcbad688286aee10233a659ee2411fa"
PLAN = "723425a9ba1149c8bf6dfb66689d097ca81ae331a9a5dee9565d9390684cffc3"
GDS = "eb8868e043adb9d405e8cc81b2ea93b6196b0a1cf3290ab7ad59f28e752335d1"
FRAME = "a646b6f0a463030c167a8d71ae080994e2c3b93590864ca32e5f66dcb9a795a0"
AMOUNT = 10951141200
LAYERS = (8, 10, 30, 50)
MASTERS = tuple(f"VIA_via{i}_{i + 1}_2100_440_1_5_410_410" for i in (1, 2, 3))
PINS = {"VGND": (16980, 77490), "VPWR": (12880, 77490)}
ORIGIN = (-920, -145, 920, 145)


def shift(box, x, y):
    l, b, r, t = box
    return l + x, b + y, r + x, t + y


def expect():
    """Use the two labeled straps and the repeating rows of the actual block."""
    return {
        (x + 50000 * i, 3780 * j): label
        for i in range(4)
        for j in range(1, 41)
        for label, (x, _) in PINS.items()
        if (j % 2 == 1) == (label == "VGND")
    }


def verify_master(shapes):
    cuts = [(-95 + i, -95, 95 + i, 95) for i in (-820, -410, 0, 410, 820)]
    plates = [
        (-965, -220, 965, 220),
        ORIGIN,
        (-965, -100, 965, 100),
        (-1050, -145, 1050, 145),
    ]
    for i, layer in enumerate((19, 29, 49)):
        required = [(LAYERS[i], plates[i]), (LAYERS[i + 1], plates[i + 1])]
        required.extend((layer, box) for box in cuts)
        require(Counter(shapes[MASTERS[i]]) == Counter(required), "changed via cell")


def sites(data):
    """Check every cut, identity transform, power stripe and grid intersection."""
    shapes, stacks = defaultdict(list), defaultdict(list)
    strips, vertical, labels = set(), set(), {}
    for owner, kind, rec in stream.elements(data):
        if kind in (0x0A00, 0x0B00):
            ref = rec[0x1206].rstrip(b"\0").decode("ascii")
            if ref in MASTERS:
                require(
                    owner == TOP and kind == 0x0A00 and set(rec) == {0x1206, 0x1003},
                    "transformed via",
                )
                stacks[unpack(">ii", rec[0x1003])].append(ref)
            continue
        layer = int.from_bytes(rec[0x0D02], "big")
        dt = int.from_bytes(rec.get(0x0E02, b""), "big")
        if owner in MASTERS:
            require(kind == 0x0800 and dt == 0, "unexpected via definition")
            shapes[owner].append((layer, stream.polygon(rec)))
        if owner != TOP:
            continue
        if layer == 50 and kind == 0x0C00:
            name = rec[0x1906].rstrip(b"\0").decode("ascii")
            if name in PINS:
                require(name not in labels, "duplicate supply label")
                labels[name] = unpack(">ii", rec[0x1003])
        elif kind in (0x0800, 0x0900) and layer in (8, 50) and dt in (0, 2):
            if kind == 0x0800 and len(rec[0x1003]) != 40:
                continue
            box = stream.polygon(rec) if kind == 0x0800 else stream.wire(rec)
            if layer == 8 and dt == 0:
                strips.add(box)
            if layer == 50:
                vertical.add((dt, box))
    verify_master(shapes)
    roster = expect()
    require(
        PINS == labels and len(roster) == 160 and roster.keys() == stacks.keys(),
        "supply grid",
    )
    for (x, y), refs in stacks.items():
        require(Counter(refs) == Counter(MASTERS), "array membership")
        require((2880, y - 220, 199200, y + 220) in strips, "Metal1 rail")
        for dt in (0, 2):
            require(
                (dt, (x - 1050, 3560, x + 1050, 151420)) in vertical,
                "Metal4 rail or pin",
            )
    return sorted(roster)


def validate(data, wires, fill):
    require(
        digest(data) == GDS
        and digest(inputs.encode(wires, fill)) == FRAME
        and digest((HERE / "plan.md").read_bytes()) == PLAN,
        "bound layout, fill or protocol",
    )
    locations = sites(data)
    require(
        sorted(stream.boxes(data)) == wires and len(wires) == 21573, "drawing mismatch"
    )
    count = Counter(wires)
    for x, y in locations:
        require(count[shift(ORIGIN, x, y)] == 2, "expected coincident pair")
    return locations


def recover(fetch=False):
    from manufacturing.panels.full_setback import patches, selection

    # Reconstruct the same starting point that supplied the negative control.
    report, base, layers, views = selection.check(fetch)
    require(
        report["status"]["meets"] is False
        and patches.END == report["status"]["rectangles_sha256"],
        "wrong control",
    )
    bare = views["bare"]
    metal = sorted(stream.boxes(bare))
    fill = sorted(map(tuple, layers["M2"]))
    return base, layers, views, metal, fill, validate(bare, metal, fill)
