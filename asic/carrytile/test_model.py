"""Exercise the exact formula on constructed, perturbed and degenerate cases."""

import random
import unittest
from fractions import Fraction as F

from . import minimax, vertices


def example(delta, offset=10**7):
    return {
        p: {p[0]: offset + y, p[1]: offset}
        for p, y in zip(vertices.PAIRS, delta, strict=True)
    }


class Projection(unittest.TestCase):
    def check(self, table):
        return vertices.verify(table, minimax.fit(table))

    def test_exact(self):
        # A deliberately large lane cost reverses the winner with no model error.
        theta = dict(zip(vertices.NAMES, (10, 6, 0), strict=True))
        table = {
            (i, j): {i: 91 + k + theta[i] + 17, j: 91 + k + theta[j]}
            for k, (i, j) in enumerate(vertices.PAIRS)
        }
        a = minimax.fit(table)
        self.assertEqual(self.check(table), 0)
        self.assertEqual(F(a["slot_cost_fs"]), 17)
        self.assertEqual(F(a["without_slot_fs"]), F(17, 2))
        self.assertEqual(self.check(example([0] * 6)), 0)

    def test_cycle(self):
        table = example([2, -2, -2, 2, 2, -2])
        self.assertEqual(self.check(table), 1)
        self.assertEqual(F(minimax.fit(table)["cycle_fs"]), 6)

    def test_asymmetric(self):
        rng = random.Random(27032027)
        for k in range(80):
            with self.subTest(k=k):
                v = [rng.randrange(-(k**3) - 3, k**3 + 5) for _ in range(6)]
                table = example(v, offset=10**18)
                z = self.check(table)
                self.assertEqual(self.check(example([-n for n in v])), z)
                self.assertEqual(self.check(example([3 * n for n in v])), 3 * z)

    def test_failures(self):
        table = example([1, 2, 3, 4, 5, 6])
        fit = minimax.fit(table)
        with self.assertRaises(ValueError):
            vertices.verify(table, {**fit, "minimum_fs": "88"})
        with self.assertRaises(ValueError):
            vertices.verify(table, {**fit, "slot_cost_fs": "99"})
        del table[vertices.PAIRS[0]]
        with self.assertRaises(ValueError):
            minimax.fit(table)
        with self.assertRaises(ValueError):
            vertices.optimum(table)
