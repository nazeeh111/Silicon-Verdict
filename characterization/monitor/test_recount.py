"""Exercise the supplementary implication and the independent quantizer."""

import unittest

from . import recount as r


class Reader(unittest.TestCase):
    def test_boundaries_need_raw_review(self):
        for x in (-100000, 200000, 800000, 1100000):
            with self.assertRaisesRegex(ValueError, "threshold"):
                r.rail([x, x, x])
        self.assertEqual(r.rail([-99999, 0, 199999]), 0)
        self.assertEqual(r.rail([800001, 1000000, 1099999]), 1)
        self.assertIsNone(r.rail([0, 900000, 0]))

    def test_unknown_byte_wrong_target(self):
        key = ("exchange4", r.PROBES[3], "low", 13)
        row = {key: dict.fromkeys(r.POLICIES, "False")}
        x = r.constrained(row, {key: (241, None, False, None)})
        self.assertEqual(x["forced_failures"], [list(key)])
        self.assertEqual(x["lane_errors"], dict.fromkeys(r.POLICIES, 0))
        for bit in (None, True):
            with self.assertRaisesRegex(ValueError, "cannot resolve"):
                r.constrained(row, {key: (241, None, bit, None)})
        with self.assertRaisesRegex(ValueError, "byte implies"):
            r.constrained(row, {key: (241, 241, False, True)})

    def test_right_bit_wrong_byte(self):
        key = ("four", r.PROBES[2], "middle", 8)
        row = {key: dict.fromkeys(r.POLICIES, "True")}
        x = r.constrained(row, {key: (8, 9, True, False)})
        self.assertEqual(x["forced_failures"], [])
        self.assertEqual(x["lane_errors"], dict.fromkeys(r.POLICIES, 1))
