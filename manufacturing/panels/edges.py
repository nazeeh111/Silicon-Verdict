"""Check inter-tile M2 clearances involving an inserted island.

Aligned rectangular neighbors are a conditional geometric test only. Signal
ports, routing channels, obstruction masks and the actual shuttle are outside it.
"""

import argparse
import json
from collections import Counter
from itertools import product

from asic.accumulator.study import unpack
from asic.fourway.delivery import save
from manufacturing.density import stream
from manufacturing.records import digest, formatted, require

from . import bounds, pairing, repair

TARGET = bounds.BASE / "abutting.json"
MARGIN = 420
W, H = bounds.size("four")


def gap(a, b):
    x = max(0, a[0] - b[2], b[0] - a[2])
    y = max(0, a[1] - b[3], b[1] - a[3])
    return x * x + y * y


def transform(box, column, row, mx, my):
    a, b, c, d = box
    if mx:
        a, c = W - c, W - a
    if my:
        b, d = H - d, H - b
    return a + W * column, b + H * row, c + W * column, d + H * row


def rim(rect):
    return min(rect[0], rect[1], W - rect[2], H - rect[3]) <= MARGIN


def load(mode, fetch=False):
    source = pairing if mode == "four" else repair
    source.verify(mode, fetch)
    folder = source.ROOT / mode
    gds = bounds.package(mode)[0][bounds.GDS]
    drawing = sorted(set(stream.boxes(gds)))
    extra = unpack(json.loads((folder / "rectangles.json").read_bytes()))["M2"]
    sides = {"wire": drawing, "fill": list(map(tuple, extra))}
    require(
        all(
            0 <= a < c <= W and 0 <= b < d <= H
            for boxes in sides.values()
            for a, b, c, d in boxes
        ),
        "out of bounds",
    )
    return {t: [box for box in group if rim(box)] for t, group in sides.items()}


def assess(left, right, offset, flip):
    neighbor = {
        t: [transform(b, *offset, *flip) for b in items] for t, items in right.items()
    }
    result = {}
    for x, y in (("fill", "fill"), ("fill", "wire"), ("wire", "fill")):
        # Any rectangle farther than 420 nm from every edge cannot participate.
        # Censor larger distances. The exact distance is retained up to equality.
        smallest = None
        errors = []
        for p in left[x]:
            for q in neighbor[y]:
                d = gap(p, q)
                if d <= MARGIN**2:
                    smallest = d if smallest is None else min(smallest, d)
                if d < MARGIN**2:
                    errors.append([p, q, d])
        result[x + "-" + y] = {
            "within_limit_nm2": smallest,
            "violations": len(errors),
            "first": errors[:1],
        }
    return result


def measure(fetch=False):
    variants = {m: load(m, fetch) for m in bounds.SINGLE}
    marks = []
    count = Counter()
    for a, b in product(bounds.SINGLE, repeat=2):
        for dc, dr in product((-1, 0, 1), repeat=2):
            if not (dc or dr):
                continue
            for x, y in product((False, True), repeat=2):
                cases = assess(variants[a], variants[b], (dc, dr), (x, y))
                tag = a + "-" + b
                count[tag] += int(any(k["violations"] for k in cases.values()))
                marks.append(
                    {
                        "base": a,
                        "neighbor": b,
                        "offset": [dc, dr],
                        "reflect": [x, y],
                        "checks": cases,
                    }
                )
    require(len(marks) == 128, "orientation coverage")
    return {
        "schema": "sv-m2-edges-1",
        "approved": False,
        "physical": False,
        "integrated": False,
        "evidence": "conditional_geometry",
        "boundary_nm": [W, H],
        "min_nm": MARGIN,
        "pins": {"four": pairing.PIN, "exchange4": repair.PINS["exchange4"]},
        "violating_orientations": dict(count),
        "cases": marks,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--record", action="store_true")
    a = p.parse_args()
    report = measure(a.fetch)
    save(TARGET, formatted(report), a.record)
    print(digest(formatted(report)), report["violating_orientations"])
