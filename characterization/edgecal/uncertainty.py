"""Worst-case intervals for every uniform phase and every allowed voltage label."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from itertools import pairwise

from manufacturing.records import require

from . import collect, reader
from .calibration import HIGH, LOW, TIME, TOLERANCE, validate


@dataclass(frozen=True)
class Lattice:
    """Coordinates preserve order and equality. A tick of 'size' is one pitch."""

    h: int
    cuts: tuple
    edges: tuple
    end: int

    @property
    def size(self):
        return 2 * len(self.cuts)

    def time(self, cell):
        i = cell // 2
        if not cell % 2:
            return self.cuts[i]
        return (
            self.cuts[i] + (self.cuts[i + 1] if i + 1 < len(self.cuts) else self.h)
        ) / 2

    @classmethod
    def make(cls, wave, step):
        points = [wave.start, wave.stop, *(t for row in wave.rows for t in row)]
        cuts = tuple(sorted({(v - wave.start) % step for v in points}))

        def encode(t):
            k, r = divmod(t - wave.start, step)
            return 2 * (k * len(cuts) + bisect_left(cuts, r))

        edges = tuple(tuple(sorted(map(encode, row))) for row in wave.rows)
        return cls(step, cuts, edges, encode(wave.stop))

    def samples(self, i, cell):
        """Return possible labels for each central or borderline sample."""
        row = self.edges[i]
        n = self.size
        ranges = []
        for index in range(-((cell - row[0]) // n), (row[-1] - cell) // n + 1):
            time = cell + index * n
            # An exact crossing belongs to the *higher* raw voltage bin.
            level = (
                81 - bisect_left(row, time) if i % 2 else 18 + bisect_right(row, time)
            )
            ranges.append((index, max(LOW, level - 1), min(HIGH, level + 1)))
        return ranges


def one_edge(ranges, down, step, offsets, keep=False):
    """Outer extrema for a single edge, attainable by choosing labels independently."""
    lower = []
    upper = []
    low_witness = {}
    high_witness = {}
    past = 0
    for i, a, b in ranges:
        # The three ordered classes are earlier plateau, central, later plateau.
        first, last = int(a > LOW) + int(a == HIGH), int(b > LOW) + int(b == HIGH)
        if down:
            first, last = 2 - last, 2 - first
        if past > first:
            return None
        past = last
        if a == LOW or b == HIGH:
            if keep:
                low_witness[i] = high_witness[i] = LOW if a == LOW else HIGH
            continue
        # The maximal high offset gives the smallest lower endpoint.
        # The minimal low offset gives the largest upper endpoint.
        values = range(a, b + 1)
        left = max(values, key=lambda j: offsets[j][1])
        right = min(values, key=lambda j: offsets[j][0])
        lower.append(i * step - offsets[left][1])
        upper.append(i * step - offsets[right][0])
        if keep:
            low_witness[i], high_witness[i] = left, right
    if not lower:
        return None
    lo, hi = max(lower), min(upper)
    require(lo <= hi, "empty bound on a covered signal")
    return lo, hi, low_witness, high_witness


def envelope(axis, cell, table, keep=False):
    edges = []
    for i, kind in enumerate(collect.DIRECTIONS):
        answer = one_edge(axis.samples(i, cell), bool(i % 2), axis.h, table[kind], keep)
        if answer is None:
            return None
        edges.append(answer)
    if any(a[1] >= b[0] for a, b in pairwise(edges)):
        return None
    a, _, c, _ = edges
    return (c[0] - a[1] - TIME, c[1] - a[0] + TIME, edges)


def witness(axis, cell, side, tables):
    """Replay an explicit noise-label choice that realizes an extremum."""
    result = envelope(axis, cell, tables, True)
    stream = []
    state = LOW
    for i, edge in enumerate(result[2]):
        # For the minimum period use the upper first rise and lower second rise.
        select = 2 + int(i == 0 and side == 0 or i == 2 and side == 1)
        for sample, label in edge[select].items():
            require(sample >= len(stream), "overlapping transitions")
            stream.extend([state] * (sample - len(stream)))
            stream.append(label)
        state = HIGH if state == LOW else LOW
    stream.extend([state] * ((axis.end - cell) // axis.size + 1 - len(stream)))
    doc = {k: {str(j): v for j, v in group.items()} for k, group in tables.items()}
    checked = reader.read(stream, axis.h, doc)
    require(checked["period_fs"][side] == result[side], "unattained extremum")
    return {"cell": cell, "phase_fs": str(axis.time(cell)), "bins": stream, **checked}


def study(wave, table, rate, target):
    valid = validate(wave, table)
    if not valid["covered"]:
        return {"status": "outside_calibration", **valid}
    step = reader.pitch(rate)
    if any(y - x <= step for x, y in wave.plateaus):
        return {"status": "plateau_too_short", **valid}
    axis = Lattice.make(wave, step)
    calibrated = {k: {int(j): v for j, v in d.items()} for k, d in table.items()}
    fails = []
    ranges = []
    for cell in range(axis.size):
        result = envelope(axis, cell, calibrated)
        if result is None:
            fails.append(cell)
            continue
        a, b, _ = result
        require(a <= wave.period <= b, "missed true period")
        ranges.append((a, b, cell))
    record = {
        "cells": axis.size,
        "missing": len(fails),
        "accepted": len(ranges),
        **valid,
    }
    if fails:
        return {
            **record,
            "status": "unresolved",
            "first_unresolved_phase_fs": str(axis.time(fails[0])),
        }
    lo = min(ranges, key=lambda v: v[0])
    hi = max(ranges, key=lambda v: v[1])
    radius = max(target - lo[0], hi[1] - target)
    extreme = [witness(axis, t[2], i, calibrated) for i, t in enumerate((lo, hi))]
    return {
        **record,
        "status": "pass" if radius <= TOLERANCE else "wide",
        "period_fs": [lo[0], hi[1]],
        "max_error_fs": radius,
        "extremes": extreme,
    }
