"""Small counterexamples for the optional, post-routing consistency analysis."""

import unittest
from fractions import Fraction
from itertools import product

from . import consistency as model
from . import switches
from .capture import PLAIN, VIEWS, outputs


class Policy(unittest.TestCase):
    def test_one_fixed_or_two_fixed_or_none(self):
        # At carry zero and k=1 the initial low pair is 01. In lane
        # zero the target moves from position zero to position one.
        lanes = [[(400, 0), (180, 1)], [(300, 0), (300, 0)]]
        result, observed = model.profile(lanes, 0, 1, 2)
        self.assertEqual(result["planned"], 1)
        self.assertEqual(result["cycle"], Fraction(1, 4))
        self.assertEqual(result["multiple"], Fraction(1, 4))
        self.assertEqual(result["unique"], Fraction(1, 2))
        self.assertEqual(result["one_step"], Fraction(3, 4))
        self.assertEqual(result["order_reversed"], Fraction(1, 2))
        self.assertEqual(observed["cycle"]["q"], "00000000")
        self.assertEqual(observed["multiple"]["q"], "00000003")

    def test_one_step_can_lose_a_recoverable_bit(self):
        lanes = [[(11, 1), (21, 0)], [(12, 0), (12, 0)]]
        result, _ = model.profile(lanes, 0, 1, 1)
        self.assertEqual(result["planned"], Fraction(1, 2))
        self.assertEqual(result["one_step"], Fraction(1, 2))
        self.assertEqual(result["best"], Fraction(3, 4))
        self.assertEqual(result["avoidable"], Fraction(1, 4))

    def test_exhaustive_three_bit_actual_sums(self):
        lanes = [[(14, 2), (10, 1)], [(11, 0), (17, 2)]]
        for c, w in product((0, 1), range(4)):
            once = cycles = best = 0
            for q in range(8):
                a = q ^ 3
                initial = a + q + c
                final = a + q + 1 - c
                any_setting = False
                unique = False
                for left, right in product(range(2), repeat=2):
                    controls = (left, right)
                    words = [q ^ (((1 << w) - 1) * u) for u in controls]
                    bits = [lane[u][1] for lane, u in zip(lanes, controls, strict=True)]
                    any_setting |= all(
                        (final ^ raw) >> bit & 1
                        for bit, raw in zip(bits, words, strict=True)
                    )
                    selected = [
                        int(bit < w and (initial ^ q) >> bit & 1) for bit in bits
                    ]
                    unique |= tuple(selected) == controls
                    if controls == (0, 0):
                        new = [
                            lane[u][1] for lane, u in zip(lanes, selected, strict=True)
                        ]
                        once += all(
                            (final ^ q ^ (((1 << w) - 1) * u)) >> j & 1
                            for u, j in zip(selected, new, strict=True)
                        )
                cycles += not unique
                best += any_setting
            got, _ = model.profile(lanes, c, 2, w)
            self.assertEqual(
                [got[k] * 8 for k in ("one_step", "cycle", "best")],
                [once, cycles, best],
            )

    def test_reject_unjustified_separation(self):
        tables = {(v, k): dict.fromkeys(outputs(v), b"same") for v, k in VIEWS}
        self.assertEqual(switches.verify_separable(tables), 224)
        tables["arithmetic", 1]["lane_0_rise.json"] = b"polarity changes the lane"
        with self.assertRaisesRegex(ValueError, "cross-lane"):
            switches.verify_separable(tables)
        self.assertEqual(len(PLAIN), 6)


if __name__ == "__main__":
    unittest.main()
