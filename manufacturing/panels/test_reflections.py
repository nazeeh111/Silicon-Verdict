"""Compare reflected integer lattices with an exhaustive physical coordinate check."""

import unittest
from itertools import product

from manufacturing.density import combine

from . import reflections as r


class Reflection(unittest.TestCase):
    def test_lattice(self):
        w, h = 7740, 6645
        metal = [
            (150, 3450, 1185, 6600),
            (1500, 4000, 2135, 6200),
            (4680, 500, 7740, 790),
            (7730, 1100, 7740, 3700),
            (4350, 6630, 6200, 6640),
        ]

        def allowed(width, height, rect):
            squares = [
                (x, y, x + 2000, y + 2000)
                for x in range(425, width - 2425 + 1, 25)
                for y in range(425, height - 2425 + 1, 25)
            ]
            blocked = {i for i, _ in combine.edges(squares, rect, square_gap=425)}
            return {s for i, s in enumerate(squares) if i not in blocked}

        initial = allowed(w, h, metal)
        self.assertTrue(initial)
        for sides in (1, 2, 3):
            W, H, projected = r.oriented(metal, w, h, sides)
            sites = allowed(W, H, projected)
            self.assertEqual({r.flip(s, W, H, sides) for s in sites}, initial)

    def test_roundtrip(self):
        for code, width, height in product(
            (1, 2, 3), (2000, 2250, 5000), (2000, 4300, 5000)
        ):
            p = (450, 750, 450 + width, 750 + height)
            q = r.flip(p, 419500, 313725, code)
            self.assertEqual(r.flip(q, 419500, 313725, code), p)
            self.assertEqual(combine.area(q), width * height)
            self.assertTrue(all(v % 25 == 0 for v in q))
