"""Exact timing budget of the non-interpolating two-pulse reader.

Periods, uncertainties and radii are integer half-femtoseconds. Rates are
integer MSa/s. Products with the rate keep the sample interval exact.
"""

from dataclasses import dataclass
from fractions import Fraction

from manufacturing.records import require

PS = 2000
UNIT = PS * 1_000_000  # rate (MSa/s) times period (half-fs)
DEFAULT_JITTER = 2 * PS
DEFAULT_U = 3 * PS


def ceildiv(x, y):
    return -(-x // y)


@dataclass(frozen=True)
class Limits:
    start: int
    stop: int
    hold: int
    original: int

    def __post_init__(self):
        require(
            all(
                type(i) is int and i > 0
                for i in (self.start, self.stop, self.hold, self.original)
            )
            and self.start < self.stop,
            "invalid zero-radius constraints",
        )

    def capacity(self, period):
        return min(period - self.start, self.stop - period, self.hold)

    def best(self, grid):
        """Maximize the admissible radius on the grid. Prefer the earlier adjacent grid point when the two tie."""
        require(type(grid) is int and grid >= 1, "grid in half-fs")
        i = (self.start + self.stop) // (grid * 2)
        return max((grid * i, grid * (i + 1)), key=self.capacity)

    def candidates(self, radius, grid):
        """Strict edges. A zero grid denotes only the original real-valued target."""
        require(
            type(radius) is int and radius >= 0 and type(grid) is int and grid >= 0,
            "timing request",
        )
        if not grid:
            return [self.original] if self.capacity(self.original) > radius else []
        if self.hold <= radius:
            return []
        items = range(
            (self.start + radius) // grid + 1, ceildiv(self.stop - radius, grid)
        )
        return sorted(
            (i * grid for i in items), key=lambda t: (abs(t - self.original), t)
        )


@dataclass(frozen=True)
class Reader:
    rate: int
    first: int = 1
    second: int = 1
    jitter: int = DEFAULT_JITTER
    u: int = DEFAULT_U

    def __post_init__(self):
        require(
            type(self.rate) is int
            and 0 < self.rate <= 100_000_000
            and all(type(m) is int and m in (1, 2) for m in (self.first, self.second))
            and all(type(z) is int and z >= 0 for z in (self.jitter, self.u)),
            "rate, uncertainty or threshold width",
        )

    def spans(self, period):
        require(
            type(period) is int and period > self.jitter, "period must exceed jitter"
        )
        least = (period - self.jitter) * self.rate // UNIT - self.second + 1
        greatest = ceildiv((period + self.jitter) * self.rate, UNIT) + self.first - 1
        return least, greatest

    def bracket(self, k):
        require(type(k) is int, "sample gap")
        return (
            (k - self.first) * UNIT - self.u * self.rate,
            (k + self.second) * UNIT + self.u * self.rate,
        )

    def extremes(self, period):
        a, b = self.spans(period)
        return self.bracket(a)[0], self.bracket(b)[1]

    def cost(self, period):
        """Exact worst radius numerator, divide by rate to get half-fs."""
        a, b = self.extremes(period)
        center = period * self.rate
        return max(center - a, b - center)

    def ps(self, period):
        return Fraction(self.cost(period), self.rate * PS)

    def fits(self, period, radius):
        require(type(radius) is int and radius >= 0, "clock radius")
        return self.cost(period) <= radius * self.rate

    def guaranteed_msa(self, radius):
        """Phase- and period-independent sufficient rate."""
        require(
            type(radius) is int and radius > self.jitter + self.u, "no sampling slack"
        )
        return ceildiv((self.first + self.second) * UNIT, radius - self.jitter - self.u)


def enumerate_spans(reader, period):
    """Alternate test from the open separation interval, no width formula."""
    possible = []
    # Start before the first pair that could include the shortest separation.
    k = max(0, (period - reader.jitter) * reader.rate // UNIT - 3)
    while (k - reader.first) * UNIT < (period + reader.jitter) * reader.rate:
        if (k + reader.second) * UNIT > (period - reader.jitter) * reader.rate:
            possible.append(k)
        k += 1
    return possible


def witness(reader, k, period):
    """Two latent crossing times strictly inside their brackets (half-fs)."""
    h = Fraction(UNIT, reader.rate)
    x = max(period - reader.jitter, (k - reader.first) * h)
    y = min(period + reader.jitter, (k + reader.second) * h)
    gap = Fraction(x + y, 2)
    a = max(0, k * h - gap)
    b = min(reader.first * h, (k + reader.second) * h - gap)
    require(x <= y and a < b, "no phase reaches this sample separation")
    t = Fraction(a + b, 2)
    require(
        0 < t < reader.first * h
        and k * h < t + gap < (k + reader.second) * h
        and abs(gap - period) <= reader.jitter,
        "nonphysical interval witness",
    )
    return t, t + gap
