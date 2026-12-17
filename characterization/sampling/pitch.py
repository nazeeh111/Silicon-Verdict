"""Continuous admissible pitches for one signal or a family sharing a target."""

from dataclasses import dataclass
from fractions import Fraction as Q
from math import ceil, floor

from manufacturing.records import require

from . import phase as protocol


@dataclass(frozen=True)
class Band:
    lo: Q
    hi: Q
    left: bool = True
    right: bool = True

    def __contains__(self, x):
        return (x > self.lo or x == self.lo and self.left) and (
            x < self.hi or x == self.hi and self.right
        )

    def __bool__(self):
        return self.lo < self.hi or (self.lo == self.hi and self.left and self.right)

    def intersection(self, other):
        x = max(self.lo, other.lo)
        y = min(self.hi, other.hi)
        return Band(x, y, x in self and x in other, y in self and y in other)

    def rates(self):
        require(self and self.lo > 0, "empty or nonpositive pitch")
        return Band(Q(1000) / self.hi, Q(1000) / self.lo, self.right, self.left)

    def text(self):
        return (
            ("[" if self.left else "(")
            + str(self.lo)
            + ", "
            + str(self.hi)
            + ("]" if self.right else ")")
        )


DOMAIN = Band(Q(1000, max(protocol.RATES)), Q(1000, min(protocol.RATES)))


def union(intervals):
    items = []
    for x in sorted((v for v in intervals if v), key=lambda v: (v.lo, not v.left)):
        if (
            not items
            or x.lo > items[-1].hi
            or x.lo == items[-1].hi
            and not (x.left or items[-1].right)
        ):
            items.append(x)
        else:
            last = items[-1]
            high = max(x.hi, last.hi)
            items[-1] = Band(last.lo, high, last.left, high in last or high in x)
    return items


def common(first, second):
    # Both inputs are canonical disjoint unions sorted by increasing pitch.
    i = j = 0
    out = []
    while i < len(first) and j < len(second):
        a, b = first[i], second[j]
        c = a.intersection(b)
        if c:
            out.append(c)
        if a.hi <= b.hi:
            i += 1
        if b.hi <= a.hi:
            j += 1
    return out


def contains(bands, pitch):
    return any(pitch in b for b in bands)


@dataclass(frozen=True)
class Limits:
    w: Q  # longest closed ambiguity band
    d: Q  # shortest plateau
    p: Q  # entry on second rise less exit on first
    q: Q  # exit on second rise less entry on first

    @classmethod
    def signal(cls, signal):
        (a, b), _, (c, d), _ = signal.bands
        return cls(
            max(y - x for x, y in signal.bands),
            min(y - x for x, y in signal.plateaus),
            c - b,
            d - a,
        )

    @classmethod
    def simultaneous(cls, all_limits):
        require(all_limits, "empty waveform group")
        return cls(
            max(x.w for x in all_limits),
            min(x.d for x in all_limits),
            min(x.p for x in all_limits),
            max(x.q for x in all_limits),
        )

    def bracket(self, h):
        require(DOMAIN and h in DOMAIN, "outside pitch study")
        u = protocol.UNCERTAINTY
        if h <= self.w or (floor(self.d / h) - 1) * h < protocol.PLATEAU + u:
            return None
        lo = (ceil(self.p / h) - 2) * h - u
        hi = (floor(self.q / h) + 2) * h + u
        return (lo, hi) if lo >= protocol.MINIMUM else None

    def permitted(self, target):
        """Each generator is one of the three exact unions in resolution.md."""
        u = protocol.UNCERTAINTY
        z = Q(protocol.PLATEAU + u)
        x = Q(max(protocol.MINIMUM, target - protocol.TOLERANCE) + u)
        y = Q(target + protocol.TOLERANCE - u)
        scope = DOMAIN.intersection(Band(self.w, DOMAIN.hi, False, True))
        if not scope or self.p <= x or self.q >= y or self.d <= z:
            return []
        first = union(
            Band(z / m, self.d / (m + 1))
            for m in range(1, floor(self.d / scope.lo) + 1)
        )
        second = union(
            Band(x / i, self.p / (i + 1), True, False)
            for i in range(1, floor(self.p / scope.lo) + 1)
        )
        third = union(
            Band(self.q / (j - 1), y / j, False, True)
            for j in range(2, floor(y / scope.lo) + 1)
        )
        return common(common([scope], first), common(second, third))


def confirm(signal, traces):
    limits = Limits.signal(signal)
    target = traces["target_ps"]
    for n in protocol.RATES:
        h = Q(1000, n)
        calculated = limits.bracket(h)
        row = traces["rates"][str(n)]
        require((calculated is not None) == row["all_valid"], "admission disagreement")
        if calculated is not None:
            first = min(Q(a) for a, _ in row["intervals_ps"])
            last = max(Q(b) for _, b in row["intervals_ps"])
            require(
                calculated == (first, last)
                and (protocol.distance(calculated, target)[1] <= protocol.TOLERANCE)
                == row["all_inside"],
                "phase extrema disagreement",
            )
    return limits


def present(bands):
    return {
        "pitch_ps": [b.text() for b in bands],
        "rate_GSa_s": [b.rates().text() for b in reversed(bands)],
        "tested": [n for n in protocol.RATES if contains(bands, Q(1000, n))],
    }
