"""Check square rather than radial halos and compare the cut to exhaustive subsets."""

import unittest
from itertools import combinations

from manufacturing.density import combine

from .strict import verify


class Spacing(unittest.TestCase):
    def test_corners(self):
        a = (425, 425, 2425, 2425)
        b = (2925, 2925, 4925, 4925)
        self.assertFalse(combine.conflict(a, b))
        self.assertEqual(list(combine.edges([a], [b], square_gap=600)), [(0, 0)])
        self.assertEqual(len(combine.merge([a], [b], square_gap=600)), 1)
        with self.assertRaises(ValueError):
            verify([a, b], [], 6000, 6000)
        with self.assertRaises(ValueError):
            verify([a], [(2825, 2825, 4000, 4000)], 6000, 6000)
        verify([a, (3025, 425, 5025, 2425)], [(2850, 2850, 4000, 4000)], 6000, 6000)
        for offset in (400, 430):
            with self.assertRaises(ValueError):
                verify([(offset, 425, offset + 2000, 2425)], [], 6000, 6000)

    def test_exhaustive(self):
        a = [(500, 500, 3000, 3000), (3700, 500, 5700, 2500), (6300, 500, 8800, 3000)]
        b = [(2000, 500, 6000, 2800), (6600, 1200, 9000, 4000)]

        def legal(q):
            for (x, y, u, v), (X, Y, U, V) in combinations(q, 2):
                if max(x - U, X - u, y - V, Y - v) < 600:
                    return False
            return True

        best = max(
            combine.measure(q)
            for n in range(6)
            for q in combinations(a + b, n)
            if legal(q)
        )
        selected = combine.merge(a, b, square_gap=600)
        self.assertEqual(combine.measure(selected), best)
        self.assertTrue(legal(selected))
