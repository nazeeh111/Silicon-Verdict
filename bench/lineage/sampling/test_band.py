"""Constant-rate uncertainty is distinct from timestamp uncertainty."""

import unittest
from fractions import Fraction
from itertools import product

from . import band
from .__main__ import plan
from .bounds import PS, Reader


class GridBands(unittest.TestCase):
    def test_point(self):
        for g in (16, 109, 125, 200, 400):
            for a, b in product((1, 2), repeat=2):
                r = Reader(g * 1000, a, b)
                for p in (1086 * PS, 2035567 * 2, 2167999):
                    self.assertEqual(band.cost(p, r, 0), Fraction(r.cost(p), r.rate))
                    self.assertEqual(
                        band.feasible(p, r, 17 * PS, 0), r.fits(p, 17 * PS)
                    )

    def test_jumps(self):
        for jitter, a, g, ppm in product(
            (0, 2 * PS), (1, 2), (16, 100, 125), (0, 1, 50, 10000)
        ):
            r = Reader(g * 1000, a, 1, jitter)
            for p in (1000 * PS, 1086 * PS, 1234567):
                x = band.endpoints(p, r, ppm)
                self.assertEqual(x, band.exhaustive(p, r, ppm))
                margin = max(p - x[0], x[1] - p)
                floor = margin.numerator // margin.denominator
                for tol in (floor - 1, floor, floor + 1):
                    self.assertEqual(band.feasible(p, r, tol, ppm), tol >= margin)

    def test_retiming(self):
        exact = plan(Reader(125000), 17 * PS, True)
        interval = plan(Reader(125000), 17 * PS, True, 50)
        self.assertEqual((exact["matched_of_six"], interval["matched_of_six"]), (6, 5))
        self.assertEqual(interval["cases"]["stored/ff"]["status"], "reader_budget")
        self.assertEqual(interval["nominal_count"], 6)
        self.assertEqual(plan(Reader(109000), 17 * PS, True, 50)["matched_of_six"], 6)

    def test_small_rate(self):
        for rate in (1, 500, 1000):
            r = Reader(rate, 2, 2)
            self.assertEqual(
                band.endpoints(1000 * PS, r, 500), band.exhaustive(1000 * PS, r, 500)
            )
            self.assertFalse(band.feasible(1000 * PS, r, 25 * PS, 500))

    def test_bad_band(self):
        for n in (-1, 1_000_000, True, 0.1):
            with self.assertRaises(ValueError):
                band.endpoints(1084 * PS, Reader(16000), n)


if __name__ == "__main__":
    unittest.main()
