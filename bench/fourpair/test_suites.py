"""Compare the deletion proof with every nonempty subset of small problems."""

import random
import unittest
from itertools import combinations

from . import suites as s


class Suites(unittest.TestCase):
    def test_against_all_subsets(self):
        rng = random.Random(7103)
        for _ in range(200):
            n = rng.randrange(1, 9)
            rows = [
                [rng.randrange(10) for _ in range(5)] + [0, 10000 * rng.randrange(10)]
                for _ in range(n)
            ]
            tests = [(*rng.sample(range(5), 2), str(j)) for j in range(4)]
            guards = [(5, 6, "control")] if rng.randrange(2) else []
            leads = {}
            for width in range(1, n + 1):
                for group in combinations(range(n), width):
                    values = [max(rows[k][i] for k in group) for i in range(7)]
                    if not guards or values[6] - values[5] > 50000:
                        leads[group] = min(values[b] - values[a] for a, b, _ in tests)
            self.assertEqual(
                s.best(rows, tests, guards), max(leads.values(), default=None)
            )
            for needed in (-3, 0, 1, 4):
                rules = s.constraints(tests, guards, needed)
                active, _ = s.peel(rows, rules)
                union = {i for group, d in leads.items() if d >= needed for i in group}
                self.assertEqual(active, sorted(union))
                if active:
                    take = s.compact(rows, active, rules)
                    self.assertGreaterEqual(leads[tuple(take)], needed)

    def test_needs_two_and_equality_fails(self):
        rows = [[2, 3, 1], [2, 1, 3]]
        tests = [(0, 1, "left"), (0, 2, "right")]
        self.assertEqual(s.best(rows, tests, []), 1)
        self.assertEqual(s.peel(rows, s.constraints(tests, [], 1))[0], [0, 1])
        self.assertEqual(s.peel(rows, s.constraints(tests, [], 2))[0], [])

    def test_repeated_elimination(self):
        rows = [[3, 3], [2, 2], [1, 1]]
        result, steps = s.peel(rows, [(0, 1, "x", 1)])
        self.assertFalse(result)
        self.assertEqual([list(d) for d in steps], [[0], [1], [2]])

    def test_blocked_by_reference(self):
        self.assertIsNone(s.best([[1, 2, 0, 50000]], [(0, 1, "a")], [(2, 3, "b")]))
        self.assertEqual(s.best([[1, 2, 0, 50001]], [(0, 1, "a")], [(2, 3, "b")]), 1)
