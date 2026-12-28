"""Small exhaustive counterexamples to timing, measurement and grid claims."""

import copy
from fractions import Fraction
from itertools import combinations, product
import random
import unittest

from . import bounds, check, grid


class SharedPulse(unittest.TestCase):
    def test_discordance_requires_same_pulse(self):
        cases = [(90, 110, False, True)]
        self.assertEqual(bounds.project(cases, shared=False), (None, 20))
        self.assertEqual(bounds.project(cases), (None, 0))
        self.assertEqual(bounds.sign(bounds.project(cases)), -1)
        self.assertEqual(bounds.penalty(bounds.project(cases), 1), (0, None))
        self.assertIsNone(bounds.sign(bounds.project(cases, 1)))
        # These two assignments fit the same readings with unit lane drift.
        # A known period and a strictly ordered threshold still need a sign check.
        self.assertTrue(101 <= 100 + 1 and 100 > 100 - 1)
        self.assertTrue(99 <= 100 and 101 > 100)

    def test_two_separating_levels(self):
        obs = [(89, 91, True, True), (97, 99, False, True),
               (101, 103, False, True), (109, 111, False, False)]
        self.assertEqual(bounds.project(obs), (-22, -2))
        self.assertEqual(bounds.project(obs, 1), (-24, 0))
        self.assertEqual(bounds.project(obs, 2), (-26, 2))
        self.assertEqual(bounds.sign(bounds.project(obs, 1)), -1)
        self.assertEqual(bounds.penalty(bounds.project(obs), 1), (2, 22))
        self.assertEqual(bounds.penalty(bounds.project(obs), -1), (0, 0))
        self.assertIsNone(bounds.penalty(bounds.project(obs), 0))

    def test_no_threshold(self):
        obs = [(5, 10, False, True), (5, 10, True, False)]
        self.assertEqual(bounds.project(obs, shared=False), (-5, 5))
        self.assertIsNone(bounds.project(obs))
        self.assertIsNone(bounds.constraints(obs, 0, True))
        self.assertEqual(bounds.project(obs, 1), (-2, 2))
        # Failure is strict. An equality of a lower and an upper bound is impossible.
        self.assertIsNone(bounds.project([(10, 12, True, False), (5, 10, False, False)]))

    def test_positivity_and_one_sided(self):
        self.assertEqual(bounds.project([(1, 3, True, True)]), (None, None))
        self.assertEqual(bounds.project([(1, 3, False, False)], 4), (-7, 7))
        self.assertEqual(bounds.project([(1, 3, True, False)], 4), (-7, None))
        self.assertEqual(bounds.project([(1, 2, True, False), (1, 2, True, False)]), (0, None))

    def test_inexact_input(self):
        for args in (([], 0), ([(4, 3, True, True)], 0), ([(0, 1, True, False)], 1),
                     ([(2, 3, 1, 0)], 0), ([(2, 3, True, False)], True),
                     ([(2, 3, True, False)], -1), ([(2, 3.0, True, False)], 1)):
            with self.assertRaises(ValueError):
                bounds.project(*args)

    def test_feasible_witnesses(self):
        rng = random.Random(184177)
        for _ in range(600):
            radius = rng.randrange(4)
            thresholds = [Fraction(rng.randrange(1, 99), 5) for _ in range(2)]
            trials = []
            for j in range(rng.randint(1, 9)):
                t = Fraction(rng.randrange(10, 130), 6)
                status = [
                    value > t + rng.randint(-radius, radius) for value in thresholds
                ]
                trials.append((max(Fraction(1, 10), t - 2), t + 2, *status))
            lo, hi = bounds.project(trials, radius)
            delta = thresholds[0] - thresholds[1]
            self.assertTrue(lo is None or delta > lo)
            self.assertTrue(hi is None or delta < hi)
            self.assertEqual(bounds.constraints(trials, radius, True), (lo, hi))

    def test_against_full_graph(self):
        events = [(a, b, f, g) for a, b in [(1, 1), (1, 3), (3, 4), (5, 7)]
                  for f, g in product((False, True), repeat=2)]
        for obs in product(events, repeat=2):
            for r, shared in product((0, 1, 3), (True, False)):
                self.assertEqual(bounds.project(obs, r, shared), bounds.constraints(obs, r, shared))
        rng = random.Random(396)
        for _ in range(200):
            obs = rng.choices(events, k=rng.randint(3, 10))
            for r in (0, 1, 10):
                self.assertEqual(bounds.project(obs, r), bounds.constraints(obs, r, True))


class Periods(unittest.TestCase):
    def test_exhaustive(self):
        # All sets of at most three closed intervals in [1,5], all demands
        # one or all two. Padding to the two-point floor can occur to the right.
        domains = [(i, j) for i in range(1, 6) for j in range(i, 6)]
        total = 0
        for spacing in (1, 2, 3, 4):
            possible = [z for n in range(1, 6) for z in combinations(range(1, 6), n)
                        if all(b - a >= spacing for a, b in zip(z, z[1:]))]
            for k, size in product((1, 2), range(1, 4)):
                for selected in combinations(domains, size):
                    spans = {(a, b, k) for a, b in selected}
                    brute = next((max(2, len(z)) for z in possible
                                  if all(sum(a <= t <= b for t in z) >= k for a, b in selected)), None)
                    result = grid.solve(spans, spacing)
                    points = result["levels_ps"]
                    self.assertEqual(brute, None if points is None else len(points))
                    check.certificate(spans, spacing, 1, points, result["proof"])
                    total += 1
        self.assertEqual(total, 4600)

    def test_integer_and_strict(self):
        row = {"ordinal": 1, "threshold_fs": [100000, 200000]}
        self.assertEqual(grid.windows(row, 25, 25), (150, 149))
        row["threshold_fs"][1] += 1
        self.assertEqual(grid.windows(row, 25, 25), (150, 150))
        row["ordinal"] = 0
        self.assertIsNone(grid.windows(row, 0, 0))

    def test_incompatible(self):
        # Two individually feasible grids are not jointly schedulable.
        spans = {(30714, 30822, 2), (30735, 30890, 2)}
        result = grid.solve(spans, 101, 51)
        self.assertIsNone(result["levels_ps"])
        check.certificate(spans, 101, 51, None, result["proof"])
        for h in spans:
            self.assertEqual(len(grid.solve([h], 101, 51)["levels_ps"]), 2)

    def test_check_mutations(self):
        doc = check.read()
        base = doc["scenarios"][7]["same_cases"]
        self.assertEqual([len(base["admitted"]), len(base["levels_ps"])], [33, 18])
        variants = []
        for mode in range(7):
            d = copy.deepcopy(doc)
            record = d["scenarios"][7]["same_cases"]
            if mode == 0:
                record["proof"][0][2] += 1
            elif mode == 1:
                record["levels_ps"].pop()
            elif mode == 2:
                record["levels_ps"][1] = record["levels_ps"][0]
            elif mode == 3:
                d["rows"][0]["threshold_fs"].reverse()
            elif mode == 4:
                record["admitted"] = record["admitted"][1:]
            elif mode == 5:
                d["scenarios"][9]["closed"]["proof"].pop()
            else:
                d["approved"] = True
            variants.append(d)
        for n, altered in enumerate(variants):
            with self.subTest(n=n), self.assertRaises(ValueError):
                check.verify(altered)
