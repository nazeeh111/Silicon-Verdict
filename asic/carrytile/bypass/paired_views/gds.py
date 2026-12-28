"""Lossless edits of the two pinned GDS libraries. No placement operation."""

from collections import Counter
from dataclasses import dataclass
from struct import pack, unpack_from

from manufacturing.records import require

END = b"\x00\x04\x04\x00"


def records(raw):
    pos = 0
    while pos < len(raw):
        require(pos + 4 <= len(raw), "partial record header")
        length, kind = unpack_from(">HH", raw, pos)
        stop = pos + length
        require(4 <= length and length % 2 == 0 and stop <= len(raw), "GDS length")
        yield pos, kind, raw[pos + 4 : stop]
        pos = stop


def text(value):
    label = value.removesuffix(b"\x00")
    require(label and b"\x00" not in label, "malformed name")
    return label.decode("ascii")


def declaration(name):
    label = name.encode("ascii")
    require(0 < len(label) <= 32 and name.isidentifier(), "unsafe structure name")
    value = label + b"\x00" * (len(label) % 2)
    return pack(">HH", len(value) + 4, 0x0606) + value


@dataclass
class Stream:
    header: bytes
    cells: dict
    roots: tuple
    counts: dict

    def image(self):
        return self.header + b"".join(self.cells.values()) + END


def parse(raw, roots):
    """Only the record grammar used here, with direct references to leaf cells."""
    prefix = (0x0002, 0x0102, 0x0206, 0x0305)
    index = 0
    header = None
    name = start = None
    cells, counts = {}, {}
    end = False
    for pos, kind, value in records(raw):
        require(not end, "trailing data")
        if index < len(prefix):
            require(kind == prefix[index], "unexpected library header")
            if index == 1:
                require(len(value) == 24, "library timestamps")
            index += 1
            continue
        if start is None:
            if kind == 0x0400:
                require(not value and cells, "empty or bad library")
                end = True
                continue
            require(kind == 0x0502 and len(value) == 24, "structure header")
            if header is None:
                header = raw[:pos]
            start = pos
            continue
        if name is None:
            require(kind == 0x0606, "expected structure name")
            name = text(value)
            require(name not in cells, "duplicate structure name")
            counts[name] = Counter()
        elif kind == 0x1206:
            counts[name][text(value)] += 1
        elif kind == 0x0700:
            require(not value, "malformed structure end")
            cells[name] = raw[start : pos + 4]
            start = name = None
        else:
            require(
                kind not in (*prefix, 0x0400, 0x0502, 0x0606, 0x0B00),
                "unexpected structure record or array",
            )
    require(end and start is None, "missing library end")
    leaves = set(cells) - set(roots)
    referenced = set().union(*counts.values())
    require(
        leaves == referenced
        and set(roots) <= cells.keys()
        and all(bool(c) == (k in roots) for k, c in counts.items()),
        "unexpected roots or unresolved references",
    )
    return Stream(header, cells, tuple(roots), counts)


def rename(raw, old, new):
    stream = parse(raw, [old])
    require(new not in stream.cells, "occupied name")
    body = stream.cells[old]
    # BGNSTR is 28 bytes including the two timestamps. Only STRNAME changes.
    old_label = declaration(old)
    require(body[28:].startswith(old_label), "noncanonical structure name")
    stream.cells[old] = body[:28] + declaration(new) + body[28 + len(old_label) :]
    named = stream.image()
    rebuilt = parse(named, [new])
    require(rebuilt.counts[new] == stream.counts[old], "cell usage")
    return named


def merge(raws, names):
    require(len(raws) == len(names) == len(set(names)) == 2, "need two roots")
    a, b = [parse(raw, [name]) for raw, name in zip(raws, names, strict=True)]
    # Only BGN(LIB|STR) date words may differ. Preserve the left stream's
    # timestamps. Conflicting units or shared structures are never renamed.
    require(
        a.header[:10] == b.header[:10] and a.header[34:] == b.header[34:],
        "library header mismatch",
    )
    common = a.cells.keys() & b.cells.keys()
    require(not set(names) & common, "root collision")
    for k in common:
        require(a.cells[k][28:] == b.cells[k][28:], "conflicting cell " + k)
    union = dict(a.cells)
    union.update({k: v for k, v in b.cells.items() if k not in common})
    merged = a.header + b"".join(union.values()) + END
    parsed = parse(merged, names)
    for name, parent in zip(names, (a, b), strict=True):
        require(parsed.cells[name] == parent.cells[name], "root changed")
        require(parsed.counts[name] == parent.counts[name], "references changed")
    return merged, {
        "roots": list(names),
        "shared": sorted(common),
        "structures": len(union),
        "instances": {k: sum(parsed.counts[k].values()) for k in names},
    }
