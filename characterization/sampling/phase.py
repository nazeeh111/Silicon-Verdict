"""Exact unknown-phase envelopes for the sampled two-pulse threshold reader."""

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction as Q
from itertools import pairwise
from math import ceil, floor, inf, nextafter
from pathlib import Path

from manufacturing.records import digest, require

HERE = Path(__file__).resolve().parent
PLAN = "4929cc74fa32df316c157b4172829b6b73fad70a016cde863a3dfad57ed33135"
SUPPLEMENT = "8f57614bbb0e9919899c9a1ceee8cca208e214773172834477213c305f5b864e"
START = 35500
LEVELS = (19, 49, 50, 51, 81)
RATES = (16, 32, 40, 64, 80, 100, 160, 320)
RAILS = {"pad": 3300, "clk": 1200}
UNCERTAINTY = 2
PLATEAU = 150
MINIMUM = 300
TOLERANCE = 25


def verify_plan():
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "different sampling plan")
    require(
        digest((HERE / "resolution.md").read_bytes()) == SUPPLEMENT,
        "supplement changed",
    )


class ShapeError(ValueError):
    """A recorded waveform outside the two-isolated-pulse domain."""


def shape(ok, message):
    if not ok:
        raise ShapeError(message)


def thresholds(rail=None):
    """Inverse images of closed CSV voltage decisions under nearest-even rounding."""
    cut = {k: Q(k) for k in LEVELS}
    if rail is None:
        return cut
    require(rail in RAILS.values(), "voltage conversion")
    for k in (19, 49, 51, 81):
        mv = Q(rail * k, 100)
        neighbor = nextafter(float(mv), inf if k in (19, 51) else -inf)
        midpoint = (mv + Q(neighbor)) / 2
        require(Q(float(midpoint)) == mv and mv.denominator == 1, "threshold parity")
        cut[k] = midpoint * 100 / rail
    return cut


def intersect(samples, level):
    """All isolated changes of side, in chronological order. Retain exact equalities."""
    # An isolated idle endpoint exactly on the low plateau cutoff is
    # distinct from an extra excursion inside the acquisition window.
    if samples[0][1] == level and samples[1][1] < level:
        samples = samples[1:]
    if samples[-1][1] == level and samples[-2][1] < level:
        samples = samples[:-1]
    out = []
    previous = None
    zero = None
    for t, y in samples:
        if y == level:
            shape(zero is None and previous is not None, "flat or endpoint threshold")
            zero = t
            continue
        if previous is not None:
            x, v = previous
            change = (v < level) != (y < level)
            if zero is not None:
                shape(change, "threshold touched without crossing")
                out.append(zero)
            elif change:
                out.append(x + (level - v) * (t - x) / (y - v))
        zero = None
        previous = (t, y)
    shape(zero is None and len(out) == 4, "incomplete or extra crossing")
    return tuple(out)


def clip(points, start):
    """Include the interpolated acquisition start and every later saved point."""
    require(len(points) > 2 and points[0][0] <= start < points[-1][0], "coverage")
    require(all(a[0] < b[0] for a, b in pairwise(points)), "unordered sample time")
    for i, ((x, v), (t, y)) in enumerate(pairwise(points)):
        if x <= start < t:
            return [(start, v + (y - v) * (start - x) / (t - x)), *points[i + 1 :]]
    raise ValueError("acquisition window missing")


@dataclass(frozen=True)
class Signal:
    start: Q
    stop: Q
    roots: dict

    @property
    def period(self):
        half = self.roots[50]
        return half[2] - half[0]

    @property
    def plateaus(self):
        low = self.roots[19]
        high = self.roots[81]
        return (
            (self.start, low[0]),
            (high[0], high[1]),
            (low[1], low[2]),
            (high[2], high[3]),
            (low[3], self.stop),
        )

    @property
    def bands(self):
        return tuple(
            tuple(sorted(pair))
            for pair in zip(self.roots[49], self.roots[51], strict=True)
        )

    def validate(self):
        require(set(self.roots) == set(LEVELS), "threshold inventory")
        require(all(len(t) == 4 for t in self.roots.values()), "pulse count")
        chronological = [self.start]
        for i in range(4):
            for k in LEVELS if not i % 2 else reversed(LEVELS):
                chronological.append(self.roots[k][i])
        chronological.append(self.stop)
        shape(
            all(b > a for a, b in pairwise(chronological)), "out-of-order transitions"
        )
        return self

    @classmethod
    def read(cls, points, *, csv_mv=None):
        """Times in ps and voltages in percent of the corresponding rail."""
        require(
            all(isinstance(v, Q) for p in points for v in p), "exact signal required"
        )
        require(
            len(points) > 2 and all(a[0] < b[0] for a, b in pairwise(points)),
            "sample order",
        )
        shape(all(-14 <= v <= 114 for _, v in points), "swing")
        cut = thresholds(csv_mv)
        shape(points[0][1] <= cut[19] and points[-1][1] <= cut[19], "guard level")
        return cls(
            points[0][0], points[-1][0], {k: intersect(points, cut[k]) for k in LEVELS}
        ).validate()

    def record(self):
        return {
            "start": str(self.start),
            "stop": str(self.stop),
            "crossings": {str(k): list(map(str, v)) for k, v in self.roots.items()},
        }

    @classmethod
    def restore(cls, record):
        instance = cls(
            Q(record["start"]),
            Q(record["stop"]),
            {int(k): tuple(map(Q, v)) for k, v in record["crossings"].items()},
        ).validate()
        require(instance.record() == record, "noncanonical crossing")
        return instance


def boundaries(signal, h):
    """Sample decisions change only where a grid point hits one of these times."""
    events = [signal.start, signal.stop]
    for k in LEVELS:
        events.extend(signal.roots[k])
    return sorted({(t - signal.start) % h for t in events})


def cells(signal, h):
    """Yield isolated knots with measure zero and each open cell with its length."""
    limits = boundaries(signal, h)
    require(limits[0] == 0 and limits[-1] < h, "phase range")
    for a, b in pairwise([*limits, h]):
        yield a, Q(0)
        yield (a + b) / 2, b - a


def bracket(signal, h, phase):
    require(isinstance(h, Q) and h > 0 and 0 <= phase < h, "sampling lattice")
    origin = signal.start + phase
    # Samples at equality to a band edge are ambiguous. The plateau cutoffs
    # instead include equality. Brackets have to account for that asymmetry.
    spans = [
        (ceil((a - origin) / h) - 1, floor((b - origin) / h) + 1)
        for a, b in signal.bands
    ]
    if any(b - a > 2 for a, b in spans):
        return "ambiguous"
    if any(
        (floor((b - origin) / h) - ceil((a - origin) / h)) * h - UNCERTAINTY < PLATEAU
        for a, b in signal.plateaus
    ):
        return "plateau"
    (a, b), _, (c, d), _ = spans
    lo = (c - b) * h - UNCERTAINTY
    hi = (d - a) * h + UNCERTAINTY
    require(lo <= signal.period <= hi, "lost period")
    require(hi - lo >= 2 * (h + UNCERTAINTY), "violated pitch bound")
    if lo < MINIMUM:
        return "minimum"
    return lo, hi


def distance(window, target):
    lo, hi = window
    return max(lo - target, target - hi, 0), max(hi - target, target - lo)


def analyze(signal, rate, target):
    require(
        rate in RATES and type(target) is int and target >= MINIMUM, "sampling request"
    )
    h = Q(1000, rate)
    areas = Counter()
    knots = Counter()
    widths = Counter()
    intervals = set()
    n = 0
    for phase, size in cells(signal, h):
        n += 1
        value = bracket(signal, h, phase)
        if isinstance(value, str):
            state = value
        else:
            intervals.add(value)
            _, radius = distance(value, target)
            state = "inside" if radius <= TOLERANCE else "outside"
            widths[str(value[1] - value[0])] += size
        if size:
            areas[state] += size
        else:
            knots[state] += 1
    require(sum(areas.values()) == h and n == 2 * sum(knots.values()), "missing phase")
    accepted = areas["inside"] + areas["outside"]
    all_valid = accepted == h and set(knots) <= {"inside", "outside"}
    qualified = areas["inside"] == h and set(knots) == {"inside"}
    require(sum(widths.values()) == accepted, "phase support")
    if 3 * h / 2 + UNCERTAINTY > TOLERANCE:
        require(not qualified, "impossible all-phase qualification")
    if h + UNCERTAINTY > TOLERANCE:
        require(areas["inside"] == 0 and knots["inside"] == 0, "impossible observation")
    values = sorted(intervals)
    errors = [distance(v, target) for v in values]
    return {
        "pitch_ps": str(h),
        "all_valid": all_valid,
        "all_inside": qualified,
        "cells": n // 2,
        "knots": dict(knots),
        "mass": {k: str(v / h) for k, v in areas.items() if v},
        "width_mass": {k: str(v / h) for k, v in widths.items() if v},
        "intervals_ps": [[str(x), str(y)] for x, y in values],
        "best_ps": str(min(x for x, _ in errors)) if values else None,
        "worst_ps": str(max(y for _, y in errors)) if values else None,
        "radius_about_signal_ps": str(
            max(distance(v, signal.period)[1] for v in values)
        )
        if values
        else None,
    }
