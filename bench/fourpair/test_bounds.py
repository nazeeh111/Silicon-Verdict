"""Regression and exhaustive tests for the paired order and cost intervals."""

import unittest
from fractions import Fraction
from itertools import product
from random import Random

from . import independent
from . import ranks as r


class Bounds(unittest.TestCase):
    def check_pair(self, a, b):
        report = r.compare(a, b)
        independent.verify(a, b, report)
        return report

    def test_unattainable_marginal_sums(self):
        a = ((1, 1), (1, 1), (1, 2), (2, 2))
        b = ((1, 1), (1, 2), (1, 3), (2, 2))
        c = ((1, 1), (3, 3), (2, 2), (1, 1))
        larger = self.check_pair(a, b)
        smaller = self.check_pair(a, c)
        self.assertEqual(larger["pairwise_limits"][1], 2)
        self.assertEqual(max(larger["strict_reversal_counts"]), 1)
        self.assertEqual(smaller["pairwise_limits"][0], 1)
        self.assertEqual(min(smaller["strict_reversal_counts"]), 2)

    def test_every_small_order(self):
        intervals = ((1, 1), (1, 2), (1, 3), (2, 2), (2, 3), (3, 3))
        for box in product(intervals, repeat=4):
            self.assertEqual(r.feasible(box), independent.allowed(box))
        self.assertEqual(len(r.ORDERS), 75)
        a = ((10, 11),) * 4
        full = self.check_pair(a, a)
        self.assertEqual(full["strict_reversal_counts"], list(range(7)))
        self.assertEqual(full["winner_change"], ["same", "switch", "tie"])
        self.assertEqual(full["best_common_total_excess_fs"], [0, 1])

    def test_perturbations(self):
        g = Random(1207)

        def box():
            return tuple(tuple(sorted(g.choices(range(1, 80), k=2))) for _ in r.I)

        for _ in range(180):
            a, b = box(), box()
            self.check_pair(a, b)
            self.check_pair(tuple(reversed(b)), a)

    def test_endpoints_and_faults(self):
        a = ((1, 1), (3, 3), (5, 5), (7, 7))
        b = tuple(reversed(a))
        report = self.check_pair(a, b)
        self.assertEqual(report["best_common_total_excess_fs"], [6, 6])
        self.assertEqual(report["strict_reversal_counts"], [6])
        self.assertEqual(report["winner_change"], ["switch"])
        report["cost_witness_fs"][0][0][0] += 1
        with self.assertRaisesRegex(ValueError, "witness"):
            independent.verify(a, b, report)
        bad = r.compare(a, b)
        bad["strict_reversal_counts"] = [3]
        with self.assertRaisesRegex(ValueError, "bounds"):
            independent.verify(a, b, bad)
        with self.assertRaises(ValueError):
            r.compare(((True, 10),) * 4, a)
        with self.assertRaises(ValueError):
            r.compare(((1, 1), (1, 1), (4, 3), (5, 5)), b)
        key = {name: [1.1, 2.8] for name in r.NAMES}
        for lo, hi in r.fs_box(key):
            self.assertLessEqual(lo, Fraction(1.1) * 1000)
            self.assertGreaterEqual(hi, Fraction(2.8) * 1000)
        key["direct"] = None
        self.assertIsNone(r.fs_box(key))

    def test_discrete_interior(self):
        box = ((1, 2),) * 4
        result = self.check_pair(box, box)
        # Only two endpoints are available on the 1 fs grid, but strictly
        # ordering four *continuous* periods in the box must be possible.
        self.assertIn(6, result["strict_reversal_counts"])
        self.assertFalse(
            any(
                len(independent.reversals(a, b)) == 6
                for a, b in product(product(*box), repeat=2)
            )
        )
