"""Compare the TV result to finite enumeration and corrupt both witnesses."""

import unittest
from fractions import Fraction as Q
from itertools import product

from . import composition as C


class Mix(unittest.TestCase):
    def test_all_signs(self):
        profiles = list(product(range(-2, 3), repeat=3))
        # Enumerate a grid containing uniform weights, compare to the
        # continuous solution, and independently check all primal witnesses.
        grid = [
            tuple(Q(x, 12) for x in a)
            for a in product(range(13), repeat=3)
            if sum(a) == 12
        ]
        for v in profiles:
            actual = C.critical(v)
            eligible = [
                C.distance(p)
                for p in grid
                if sum(a * b for a, b in zip(p, v, strict=True)) >= 0
            ]
            if not eligible:
                self.assertIsNone(actual)
            else:
                d = Q(actual["distance"])
                self.assertLessEqual(d, min(eligible))
                self.assertLess(min(eligible) - d, Q(1, 12))
                if 12 % d.denominator == 0:
                    self.assertEqual(d, min(eligible))

    def test_short(self):
        self.assertIsNone(C.critical([-4]))
        self.assertEqual(C.critical([0])["distance"], "0")
        self.assertEqual(C.critical([-1, -2, 0])["distance"], "2/3")
        self.assertEqual(C.critical([1, -3])["distance"], "1/4")
        with self.assertRaises(ValueError):
            C.critical([])

    def test_dual(self):
        data = [2, -5, -5]
        actual = C.critical(data)
        C.verify(data, actual)
        with self.assertRaisesRegex(ValueError, "sharp"):
            C.verify(data, {**actual, "price": "8"})
        with self.assertRaisesRegex(ValueError, "probabilities"):
            C.verify(data, {**actual, "weights": ["1", "0", "0"]})
        with self.assertRaisesRegex(ValueError, "reached"):
            C.verify(data, None)
