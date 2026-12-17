"""Cross-check the clearance curve and implication search by enumeration."""

import unittest
from itertools import combinations
from random import Random

from . import certificate as c
from . import clearance


class Conditions(unittest.TestCase):
    def test_all(self):
        rng = Random(2720)
        for _ in range(160):
            n = rng.randrange(1, 9)
            rows = [
                [rng.randrange(12) for k in range(5)] + [0, rng.randrange(12)]
                for i in range(n)
            ]
            gaps = [(*rng.sample(range(5), 2), str(j)) for j in range(4)]
            guards = [(5, 6, "all")]
            possibilities = {}
            for k in range(1, n + 1):
                for group in combinations(range(n), k):
                    vector = [max(rows[i][j] for i in group) for j in range(7)]
                    possibilities[sum(1 << i for i in group)] = (
                        min(vector[y] - vector[x] for x, y, _ in gaps),
                        vector[6] - vector[5],
                    )
            actual = clearance.path(rows, gaps, guards)
            self.assertEqual(
                max(z[0] for z in actual), max(x for x, _ in possibilities.values())
            )
            for lower in range(-11, 12):
                valid = {k: e for k, (d, e) in possibilities.items() if d >= lower}
                self.assertEqual(
                    max(valid.values(), default=None),
                    max((e for d, e, _ in actual if d >= lower), default=None),
                )
                rules = c.encoding(rows, [(i, j) for i, j, _ in gaps], {}, lower, False)
                solution = c.close(rules, n)
                if not valid:
                    self.assertEqual(solution, 0)
                else:
                    total = 0
                    for k in valid:
                        total |= k
                    self.assertEqual(solution, total)
                    witness = c.minimum(rules, solution, solution.bit_count())
                    self.assertIn(witness, valid)
                    self.assertEqual(
                        witness.bit_count(), min(k.bit_count() for k in valid)
                    )

    def test_strict_control(self):
        clauses = c.encoding([[50000], [50001]], [], {0: 0}, 100, True)
        self.assertFalse(c.supported(clauses, 1))
        self.assertTrue(c.supported(clauses, 2))
        self.assertEqual(c.close(clauses, 2), 3)
        self.assertEqual(c.minimum(clauses, 3, 2), 2)
