"""Deliberately introduce a neighboring wire one grid step too close."""

import unittest

from .edges import H, W, assess, gap, rim, transform


class Edges(unittest.TestCase):
    def test_abutting(self):
        a = {"fill": [(W - 1210, 900, W - 210, 1900)], "wire": []}
        b = {"fill": [], "wire": [(210, 1000, 305, 1700)]}
        baseline = assess(a, b, (1, 0), (False, False))["fill-wire"]
        self.assertEqual(baseline["within_limit_nm2"], 420**2)
        self.assertEqual(baseline["violations"], 0)
        b["wire"] = [(205, 1000, 305, 1700)]
        self.assertEqual(
            assess(a, b, (1, 0), (False, False))["fill-wire"]["violations"], 1
        )
        self.assertEqual(
            assess(a, b, (1, 0), (True, False))["fill-wire"]["violations"], 0
        )

    def test_corner(self):
        r = (210, 210, 1250, 1300)
        self.assertTrue(rim(r))
        mate = transform(r, -1, -1, True, True)
        self.assertEqual(gap(r, mate), 2 * 420**2)
        for mx in [False, True]:
            for my in [False, True]:
                self.assertEqual(transform(transform(r, 0, 0, mx, my), 0, 0, mx, my), r)
        self.assertFalse(rim((421, 421, W - 421, H - 421)))
