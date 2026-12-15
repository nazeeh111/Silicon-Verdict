import unittest
from itertools import product

from . import ties


class Ties(unittest.TestCase):
    def test_all_weak_orders(self):
        for a, b, h in product(range(-2, 3), repeat=3):
            u, v = min(a, h), min(b, h)

            def k(name, x=a, y=b, z=h):
                return ties.choice(name, (x, y), z)

            self.assertEqual(k("first"), int(v > u))
            self.assertEqual(k("last"), int(v >= u))
            self.assertEqual(k("lead"), int(b > a))
            self.assertEqual(k("abstain") is None, a == b or h <= min(a, b))
            self.assertEqual(k("first"), 1 - ties.choice("last", (b, a), h))

    def test_cap_forces_wrong_choice(self):
        sample = {"leads": [-30, 20], "headroom": -50, "score": -50, "winner": 0}
        v = ties.one(sample, -55, [-8, -9])
        self.assertEqual(v["first_reversals"], 1)
        self.assertEqual(v["first_loss_fs"], 17)
        self.assertEqual(v["strict_reversals"], 0)
        self.assertEqual(v["abstain_orders"], 0)
        self.assertEqual(v["lead_reversals"], 0)
        self.assertRaises(ValueError, ties.one, dict(sample, winner=1), -55, [-8, -9])

    def test_near_control_does_not_pass(self):
        sample = {"leads": [-30, 20], "headroom": 10, "score": 10, "winner": 1}
        v = ties.one(sample, 50000, [-70000, -90000])
        self.assertEqual(v["first_passes"], 0)
        self.assertEqual(v["lead_loss_fs"], 0)
