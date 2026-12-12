"""Read the restricted M2 drawing subset of the actual binary GDS directly.

Reject anything outside the known grammar. Coordinates are signed integer nm.
This reader has no library dependency. The second reader is KLayout.
"""

import itertools
from collections import defaultdict
from struct import unpack, unpack_from

from manufacturing.records import TOP, require

ELEMENTS = (0x0800, 0x0900, 0x0A00, 0x0B00, 0x0C00, 0x1400, 0x1500, 0x2D00)
UNITS = bytes.fromhex("3e4189374bc6a7f03944b82fa09b5a54")


def elements(data):
    start = None
    owner = None
    index = 0
    record = {}
    unit = False
    while index < len(data):
        size, code = unpack_from(">HH", data, index)
        require(
            size >= 4 and size % 2 == 0 and index + size <= len(data), "bad GDS record"
        )
        value = data[index + 4 : index + size]
        index += size
        if code == 0x0305:
            require(not unit and value == UNITS, "unknown DBU")
            unit = True
        if code == 0x0606:
            require(owner is None, "nested cell")
            owner = value.rstrip(b"\x00").decode("ascii")
        if code == 0x0700:
            require(start is None, "bad cell end")
            owner = None
        if code in ELEMENTS:
            require(start is None and owner and unit, "bad element")
            start = code
            record = {}
        elif start is not None:
            require(code not in record, "repeated field")
            if code == 0x1100:
                yield owner, start, record
                start = None
            else:
                record[code] = value
        else:
            require(
                code
                in (0x0002, 0x0102, 0x0206, 0x0305, 0x0400, 0x0502, 0x0606, 0x0700),
                "unknown record",
            )
    require(code == 0x0400 and owner is None and start is None, "bad stream end")


def wire(record):
    ptype = int.from_bytes(record[0x2102], "big")
    (w,) = unpack(">i", record[0x0F03])
    require(ptype in (0, 2, 4) and w > 0 and w % 2 == 0, "bad path style")
    expected = {0x0D02, 0x0E02, 0x1003, 0x0F03, 0x2102}
    h = w // 2
    if ptype == 4:
        expected.update({0x3003, 0x3103})
        a, b = (unpack(">i", record[k])[0] for k in (0x3003, 0x3103))
    else:
        a = b = h if ptype == 2 else 0
    require(set(record) == expected, "unknown shape attributes")
    x, y, u, v = unpack(">4i", record[0x1003])
    if x > u or y > v:
        x, y, u, v = u, v, x, y
        a, b = b, a
    require(x == u or y == v, "nonrectangular path")
    if x == u:
        return x - h, y - a, x + h, v + b
    return x - a, y - h, u + b, v + h


def polygon(record):
    require(set(record) == {0x0D02, 0x0E02, 0x1003}, "unknown boundary attributes")
    points = list(zip(*[iter(unpack(">10i", record[0x1003]))] * 2))
    require(points[0] == points[-1] and len(set(points)) == 4, "invalid loop")
    xs, ys = zip(*points)
    require(
        len(set(xs)) == len(set(ys)) == 2
        and all(p[0] == q[0] or p[1] == q[1] for p, q in itertools.pairwise(points)),
        "expected rectangle",
    )
    return min(xs), min(ys), max(xs), max(ys)


def boxes(data, layer=10):
    definitions = defaultdict(list)
    refs = defaultdict(list)
    for owner, kind, fields in elements(data):
        if kind in (0x0A00, 0x0B00):
            ref = fields[0x1206].rstrip(b"\x00").decode("ascii")
            refs[ref].append((owner, kind, fields))
            continue
        number = int.from_bytes(fields[0x0D02], "big")
        dt = int.from_bytes(fields.get(0x0E02, b""), "big")
        require(
            (number, dt) not in {(189, 0), (39, 4), (160, 0)},
            "boundary or fill rule scope changed",
        )
        if number != layer:
            continue
        require(kind in (0x0800, 0x0900) and dt == 0, "unexpected metal layer")
        definitions[owner].append((wire if kind == 0x0900 else polygon)(fields))
    result = definitions.pop(TOP)
    require(TOP not in refs, "nested top")
    for name, items in definitions.items():
        require(name.startswith("VIA_") and refs[name], "unbound cell")
        for owner, kind, rec in refs[name]:
            require(
                owner == TOP and kind == 0x0A00 and set(rec) == {0x1206, 0x1003},
                "transformed via",
            )
            dx, dy = unpack(">ii", rec[0x1003])
            result.extend((a + dx, b + dy, c + dx, d + dy) for a, b, c, d in items)
    require(
        all(
            a < c and b < d and not any(n % 5 for n in (a, b, c, d))
            for a, b, c, d in result
        ),
        "unusable metal",
    )
    return result
