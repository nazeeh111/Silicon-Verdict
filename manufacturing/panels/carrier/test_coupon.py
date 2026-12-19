"""Pointwise checks of fixture placement and broken controls."""

import unittest
from itertools import combinations

from . import coupon, inputs


class Fixture(unittest.TestCase):
    def test_grid(self):
        inputs.snapshot()
        sites = inputs.positions()
        self.assertEqual(len(sites), 320)
        self.assertEqual(len({(x, y) for x, y, o in sites.values()}), 320)
        self.assertEqual({p[2] for p in sites.values()}, {"FN", "FS", "N", "S"})
        self.assertEqual(
            {inputs.site(m, b)[2] for m, b in inputs.SAMPLES}, {"FN", "FS", "N", "S"}
        )
        for params in ((5, 0), (2, 9), (1, -1), (24, 0), (3, 16)):
            with self.assertRaisesRegex(ValueError, "masked"):
                inputs.site(*params)

    def test_regions(self):
        for a, b in combinations(coupon.regions().values(), 2):
            self.assertGreaterEqual(
                max(a[0] - b[2], b[0] - a[2], a[1] - b[3], b[1] - a[3]), 3000
            )
        rect = (0, 0, inputs.W, inputs.H)
        for m, b in inputs.SAMPLES:
            site = inputs.site(m, b)
            x, y, _ = site
            self.assertEqual(
                coupon.place(rect, site), (x, y, x + inputs.W, y + inputs.H)
            )
            for r in (rect, (-500, 20, 500, 1020), (5010, 6010, 8510, 9510)):
                copy = coupon.place(r, site)
                self.assertEqual(coupon.local(copy, site), r)
                self.assertTrue(coupon.contains(copy, coupon.rect(site)))
