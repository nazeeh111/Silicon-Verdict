"""Controls for ideal sampled envelopes, including threshold ties."""

import unittest
from fractions import Fraction
from itertools import product
from math import ceil, floor
from random import Random

from . import sample
from . import sample_check as check


def direct(meter, t):
    """Check every phase cell and every equality for the two delivery extremes."""
    h = Fraction(1000, meter.rate)
    d = meter.delivery
    lowers, uppers = [], []
    for spacing in (t - d, t, t + d):
        cut = (-spacing) % h
        phases = {0, cut, cut / 2, (h + cut) / 2}
        for p in phases:
            x, y = p / h, (p + spacing) / h
            a1, b1 = ceil(x) - 1, floor(x) + 1
            a2, b2 = ceil(y) - 1, floor(y) + 1
            lowers.append((a2 - b1) * h - 2)
            uppers.append((b2 - a1) * h + 2)
    scale = meter.rate * 1000
    return min(lowers) * scale, max(uppers) * scale


class Readings(unittest.TestCase):
    def test_all_phase_cells(self):
        for rate, b in product(sample.RATES, (0, 25)):
            meter = sample.Meter(rate, b)
            safe = sample.Meter(rate, b, True)
            alternative = check.reader(rate, b, False)
            for x in (30000 - b, 30000 + b, 30001 + b, 30225, 30251, 43981, 73062):
                self.assertEqual(direct(meter, x), meter.bounds(x))
                self.assertEqual(alternative(x), meter.bounds(x))
                lo, hi = meter.bounds(x)
                left, right = safe.bounds(x)
                self.assertTrue(left <= lo <= hi <= right)

    def test_exact_grid_residues(self):
        meter = sample.Meter(16, 0)
        # Both rises on samples. Both brackets span two sample intervals.
        self.assertEqual(
            meter.bounds(30000), ((30000 - 127) * 16000, (30000 + 127) * 16000)
        )
        self.assertEqual(meter.g, 127)
        self.assertEqual(meter.bounds(30001)[0], meter.bounds(30000)[0] + 1000000)
        self.assertEqual(meter.bounds(29999)[1], meter.bounds(30000)[1] - 1000000)
        self.assertEqual(meter.bounds(30001)[1], meter.bounds(30000)[1])

    def test_adjacent_and_closed_intervals(self):
        # A slow-threshold equality fails, a fast-threshold equality passes.
        for rate, b, symmetric in product(
            (16, 25, 40, 63, 80, 160, 320), (0, 25), (False, True)
        ):
            m = sample.Meter(rate, b, symmetric)
            for x in range(30000, 30126, 7):
                y = m.after(x)
                self.assertLess(m.bounds(x)[1], m.bounds(y)[0])
                self.assertGreaterEqual(m.bounds(x)[1], m.bounds(y - 1)[0])
                lo, hi = m.bounds(x)
                fast = lo // rate - 25000
                slow = hi // rate + 25001
                a, z = m.window(fast, slow)
                self.assertTrue(a <= x <= z)
                self.assertLess(m.bounds(a - 1)[0], (fast + 25000) * rate)
                self.assertGreaterEqual(m.bounds(z + 1)[1], (slow - 25000) * rate)
                self.assertLess(m.window(fast, slow - 1)[1], x)
                self.assertGreater(m.window(fast + 1, slow)[0], x)

    def test_tiny_grids_against_exhaustive_search(self):
        rng = Random(396)
        for r, b in ((320, 0), (160, 0), (80, 0), (320, 25)):
            m = sample.Meter(r, b)
            # Irregular endpoints, holes, zero support, unequal lane weights.
            for _ in range(18):
                right = 1001 + rng.randrange(3, 85)
                slots = []
                for n in range(10):
                    a, z = sorted(rng.choices(range(1000, right + 1), k=2))
                    slots.append((a, z, n % 2, rng.choice([1, 2, 3, 47, 2**62])))
                actual = sample.offers(slots, m)
                best = {k: 0 for k in ((1, 1), (1, 2), (2, 2))}

                def floor_at(points, k, windows=slots):
                    return min(
                        sum(
                            w
                            for a, z, v, w in windows
                            if v == side and sum(a <= t <= z for t in points) >= k
                        )
                        for side in (0, 1)
                    )

                for x in range(1000, right + 1):
                    goal = floor_at([x], 1)
                    best[1, 1] = max(best[1, 1], goal)
                    # A second request can be unused.
                    best[1, 2] = max(best[1, 2], goal)
                    for y in range(x + 1, right + 1):
                        if m.bounds(x)[1] >= m.bounds(y)[0]:
                            continue
                        best[1, 2] = max(best[1, 2], floor_at([x, y], 1))
                        best[2, 2] = max(best[2, 2], floor_at([x, y], 2))
                self.assertEqual(best, {key: -v[0] for key, v in actual.items()})

    def test_request_shortfall_and_measured_overlap(self):
        meter = sample.Meter(56, 0)
        scale = meter.rate * 1000
        self.assertEqual(meter.bounds(30215)[1], 30252 * scale)
        self.assertEqual(meter.bounds(30285)[0], 30248 * scale)
        self.assertEqual(meter.after(30215), 30286)
        self.assertGreater(meter.bounds(30286)[0], 30252 * scale)
        for b in (0, 25):
            # The two true periods are separated even in the earlier
            # grid. It is the measurement that cannot certify the order.
            x, y = 30781, 30832
            self.assertLess(x + b, y - b)
            m = sample.Meter(56, b)
            self.assertGreater(m.bounds(x)[1], m.bounds(y)[0])
            if b == 0:
                self.assertEqual(m.bounds(x)[1] - m.bounds(y)[0], 4 * scale)
            self.assertIsNone(sample.score({}, m, [x, y], 2))

    def test_invalid_instrument(self):
        for pair in ((0, 0), (15, 25), (340, 25), (80, -1), (32, False), (32, 3)):
            with self.assertRaises(ValueError):
                sample.Meter(*pair)
