"""Outer area bound for square Metal2 fill, including partial edge crossings.

Coordinates are integer nanometres. The potential lower-left origins are
continuous. Only cells wholly ruled out by a single wire are discarded.
"""

import argparse
from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
from itertools import chain
from math import isqrt

from characterization.shuttle27 import process
from manufacturing.density import stream
from manufacturing.devices.sources import GDS
from manufacturing.panels.corners.audit import union
from manufacturing.records import digest, formatted, require

from . import inputs as i

C = 420
R = C // 2
AREA = i.W * i.H
MINIMUM = AREA * 35 // 100
SIDES = (1000, 3500)
STEPS = (20, 10)
REPORT = i.HERE / "bounds.json"
ARC = (0, 150, 295)


@lru_cache(maxsize=2)
def wires(mode):
    original = process.inputs(mode)[1][GDS]
    require(digest(original) == i.GDS[mode], "GDS changed")
    rect = sorted(set(stream.boxes(original)))
    require(
        len(rect) == {"four": 22402, "exchange4": 22498}[mode],
        "unexpected rectangle count",
    )
    return rect


def grow(bits, n):
    """OR each bit into n consecutive output columns starting there."""
    step = 1
    while step < n:
        extra = min(n - step, step)
        bits |= bits << extra
        step += extra
    return bits


def windows(rows, n):
    """Vertical OR over a moving window, using two stacks."""
    left = []
    right = []
    for r in rows:
        if len(left) + len(right) == n:
            if not left:
                partial = 0
                while right:
                    partial |= right.pop()[0]
                    left.append(partial)
            left.pop()
        right.append((r, (right[-1][1] if right else 0) | r))
        if len(left) + len(right) == n:
            yield right[-1][1] | (left[-1] if left else 0)


def covers():
    """Strict interior witnesses for the 420 nm Euclidean exclusion disk."""
    steps = [(x, isqrt(C * C - 1 - x * x)) for x in ARC]
    return sorted(set(steps + [(y, x) for x, y in steps]))


def origins(s, h, obstacles, width, height):
    """Bit j in row k is the box starting at (j*h-s,k*h-s)."""
    nx, ny = (width + s) // h, (height + s) // h
    base = 1 << (ny - 1).bit_length()
    tree = [0] * (2 * base)
    pairs = covers()
    for x, y, u, v in obstacles:
        for dx, dy in pairs:
            l = max(0, (x - dx + h - 1) // h)
            r = min(nx, (u + s + dx) // h)
            b = max(0, (y - dy + h - 1) // h) + base
            t = min(ny, (v + s + dy) // h) + base
            if l >= r or t <= b:
                continue
            mask = ((1 << (r - l)) - 1) << l
            while b < t:
                if b & 1:
                    tree[b] |= mask
                    b += 1
                if t & 1:
                    t -= 1
                    tree[t] |= mask
                b //= 2
                t //= 2
    for q in range(1, base):
        tree[q * 2] |= tree[q]
        tree[q * 2 + 1] |= tree[q]
        tree[q] = 0
    high = (1 << nx) - 1
    for j in range(base, base + ny):
        yield high ^ tree[j]
        tree[j] = 0


def support(s, h, obstacles, width=i.W, height=i.H):
    """Cover all possible clipped, enlarged islands with cells of side h."""
    require(
        h > 0 and all(x % h == 0 for x in (s, width, height, C)), "indivisible grid"
    )
    n = 1 + (s + C) // h
    mask = (1 << ((width + C) // h)) - 1
    rows = (
        (grow(v, n) >> (s // h)) & mask for v in origins(s, h, obstacles, width, height)
    )
    pads = (0,) * (C // h)
    yield from windows(chain(pads, rows, pads), n)


def weight(s):
    """Maximum ratio of a clipped box area to its diamond expansion."""
    return Fraction(s * s, s * s + 4 * s * R + 2 * R * R)


def budget(drawn, fine, big):
    require(0 <= big <= fine and 0 <= drawn <= AREA, "area inventory")
    metal = drawn + (fine - big) * weight(SIDES[0]) + big * weight(SIDES[1])
    up = (metal.numerator + metal.denominator - 1) // metal.denominator
    return {
        "union_nm2": fine,
        "large_nm2": big,
        "total_upper_nm2": up,
        "shortfall_lower_nm2": MINIMUM - up,
        "strictly_below": up < MINIMUM,
    }


def measure(mode, h):
    rect = wires(mode)
    drawn = union(rect)
    require(
        drawn == {"four": 5026017600, "exchange4": 5074340475}[mode], "wrong drawing"
    )
    small, large = (support(side, h, rect) for side in SIDES)
    hashes = [sha256(), sha256()]
    n = (i.W + C) // h
    stride = (n + 7) // 8
    cap = big = lines = 0
    for a, b in zip(small, large, strict=True):
        hashes[0].update(a.to_bytes(stride, "little"))
        hashes[1].update(b.to_bytes(stride, "little"))
        cap += (a | b).bit_count()
        big += b.bit_count()
        lines += 1
    require(lines == (i.H + C) // h, "wrong sweep height")
    return {
        "step_nm": h,
        "drawn_nm2": drawn,
        "gds": i.GDS[mode],
        "mask_shape": [lines, n],
        "support_sha256": [d.hexdigest() for d in hashes],
        **budget(drawn, cap * h * h, big * h * h),
    }


def study():
    i.snapshot()
    levels = {}
    for mode in i.MODES:
        levels[mode] = {}
        for step in STEPS:
            r = measure(mode, step)
            levels[mode][str(step)] = r
            print(
                mode,
                step,
                r["shortfall_lower_nm2"],
                "nm^2 minimum shortfall",
                flush=True,
            )
    return {
        "schema": "sv-27a-square-limit-1",
        "source": i.PIN,
        "step_witnesses": covers(),
        "physical": False,
        "approved": False,
        "integrated": False,
        "goal_nm2": MINIMUM,
        "area_nm2": AREA,
        "sides_nm": SIDES,
        "diameter_nm": C,
        "bounds": levels,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    value = formatted(study())
    if args.record:
        with REPORT.open("xb") as f:
            f.write(value)
    require(value == REPORT.read_bytes(), "bound did not reproduce")
    print("BOUND", digest(value))
