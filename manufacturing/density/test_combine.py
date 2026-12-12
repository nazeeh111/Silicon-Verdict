"""Independent tests of the conflict graph, maximal pairwise mix and detection controls."""

import random
import unittest
from itertools import combinations

from .combine import conflict, measure, merge, verify


def good(shapes):
    for x, y in combinations(shapes, 2):
        dx = (
            min(abs(a - b) for a in (x[0], x[2]) for b in (y[0], y[2]))
            if x[0] > y[2] or y[0] > x[2]
            else 0
        )
        dy = (
            min(abs(a - b) for a in (x[1], x[3]) for b in (y[1], y[3]))
            if x[1] > y[3] or y[1] > x[3]
            else 0
        )
        if dx**2 + dy**2 < 420**2:
            return False
    return True


class Mixture(unittest.TestCase):
    def test_spacing(self):
        box = (500, 500, 1500, 1500)
        self.assertFalse(conflict(box, (1920, 500, 2920, 1500)))
        self.assertTrue(conflict(box, (1915, 500, 2915, 1500)))
        self.assertFalse(conflict(box, (1800, 1800, 2800, 2800)))
        self.assertTrue(conflict(box, (1795, 1795, 2795, 2795)))
        with self.assertRaisesRegex(ValueError, "wire separation"):
            verify([box], [(1800, 1700, 2800, 2700)], 4000, 4000)
        with self.assertRaisesRegex(ValueError, "fill separation"):
            verify([box, box], [], 4000, 4000)
        with self.assertRaisesRegex(ValueError, "shape limits"):
            verify([(500, 500, 1505, 1495)], [], 4000, 4000)

    def test_bruteforce(self):
        rng = random.Random(535)

        def layout():
            s = []
            for _ in range(15):
                x, y = (rng.randrange(100, 1400) * 5 for _ in range(2))
                r = (
                    x,
                    y,
                    x + rng.randrange(200, 600) * 5,
                    y + rng.randrange(200, 600) * 5,
                )
                if good([*s, r]):
                    s.append(r)
                if len(s) == 4:
                    break
            return s

        for _ in range(24):
            a, b = layout(), layout()
            union = a + b
            best = max(
                measure(q)
                for n in range(len(union) + 1)
                for q in combinations(union, n)
                if good(q)
            )
            selected = merge(a, b)
            self.assertTrue(good(selected))
            self.assertEqual(measure(selected), best)
            self.assertEqual(measure(merge(b, a)), best)
