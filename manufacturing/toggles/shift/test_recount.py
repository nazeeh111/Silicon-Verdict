"""Fault controls for the independent paired comparison reader."""

import unittest

from . import recount as r


class Checks(unittest.TestCase):
    def test_refuse_disagreement(self):
        a = {"lower": (2, 2), "upper": (9, 9)}
        b = {"lower": (3, 3), "upper": (12, 12)}
        spans = [-10, -8, 4, 6] + [-8, 4] * 8 + [-5, -4]
        code = r.flags(spans, a, b, (-6, -3))
        self.assertEqual(code, "0" * 10 + "W")
        spans[4:6] = [1, 3]
        with self.assertRaisesRegex(ValueError, "incompatible"):
            r.flags(spans, a, b, (-6, -3))

    def test_reject_ties_or_signs_without_separation(self):
        self.assertEqual(r.choose(0, 0), 0)
        for bounds in [(-1, 0), (0, 1), (-1, 1)]:
            self.assertRaises(ValueError, r.choose, *bounds)
        self.assertRaises(ValueError, r.radius, (5, 6), (6, 7))

    def test_integer_threshold(self):
        self.assertEqual(r.radius((1, 1), (2, 2)), [r.RADIUS // 3, r.RADIUS // 3 + 1])
        self.assertEqual(r.radius((2, 2), (6, 6)), [r.RADIUS // 2] * 2)
        self.assertEqual(r.gap((5, 9), (14, 15)), (-10, -5))

    def test_opposite_sides(self):
        a = {"lower": (22, 22), "upper": (26, 26)}
        b = {"lower": (14, 14), "upper": (17, 17)}
        right = [6, 6, 11, 11] + [7, 10] * 8 + [8, 8]
        left = [-11, -11, -6, -6] + [-10, -7] * 8 + [-8, -8]
        self.assertEqual(r.flags(right, a, b, (8, 8)), "E" * 11)
        self.assertEqual(r.flags(left, b, a, (-8, -8)), "W" * 11)


if __name__ == "__main__":
    unittest.main()
