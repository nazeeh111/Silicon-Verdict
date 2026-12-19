"""Test simultaneous certificate boundaries, ties and rank arithmetic."""

import itertools
import unittest
from fractions import Fraction as Q

from . import limits as l


class Perturbation(unittest.TestCase):
    def test_boundaries(self):
        # Ratio (1001-999)/(1001+999) is exactly 1,000 ppm.
        w, box = l.ordered([(1001, 1001), (999, 999), (1010, 1020)])
        self.assertEqual(w, 1)
        self.assertEqual(l.radius(box), (10**12, 10**12))
        self.assertEqual(l.counts(box, 999999), (True, True))
        self.assertEqual(l.counts(box, 1000000), (False, False))
        self.assertEqual(l.counts((998, 999, 1001, 1001), 1000000), (False, True))
        for bad in (
            [(1, 2), (2, 3)],
            [(0, 0), (0, 0)],
            [(3, 1), (5, 6)],
            [(-1, 2), (5, 5)],
            [(9, 9)],
        ):
            self.assertRaises(ValueError, l.ordered, bad)
        for t in (True, 1.2, -1, 10**9):
            self.assertRaises(ValueError, l.counts, box, t)

    def test_unordered_runner_up(self):
        ranges = [(13, 19), (7, 11), (15, 17)]
        w, box = l.ordered(ranges)
        self.assertEqual(w, 1)
        self.assertEqual(box, (7, 11, 13, 17))
        lo, hi = l.radius(box)
        for v in itertools.product(*ranges):
            i, j, _ = sorted(v)
            r = Q(j - i, i + j)
            self.assertLessEqual(lo, r * l.UNIT)
            self.assertLessEqual(r * l.UNIT, hi)
            self.assertEqual((1 + r) * i, (1 - r) * j)
            for k in l.PPB:
                a, b = l.counts(box, k)
                actual = all(
                    v[w] * (10**9 + k) < u * (10**9 - k)
                    for idx, u in enumerate(v)
                    if idx != w
                )
                self.assertLessEqual(a, actual)
                self.assertLessEqual(actual, b)


if __name__ == "__main__":
    unittest.main()
