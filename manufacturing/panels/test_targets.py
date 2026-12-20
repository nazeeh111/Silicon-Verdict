"""Keep command selection, placement and the two archived seeds aligned."""

import unittest

from . import pairing, repair


class TestTargets(unittest.TestCase):
    def test_named_seeds(self):
        for mode in pairing.ELIGIBLE:
            layers, boxes = pairing.seed(mode)
            self.assertEqual(len(boxes), layers["M2"]["count"])
            self.assertIn(mode, repair.ELIGIBLE)
            self.assertTrue(pairing.plan(mode).is_file())
            pairing.check_target("panel_" + mode)

    def test_unrelated_or_conflicting(self):
        for key in (
            "four",
            "panel_offsetwide",
            "panel_offsetswapwide",
            "panel_exchange4",
            "panel_carrybase",
            "panel_carryrace",
            "panel_carryfliprace",
            "panel_carrytile",
            "panel_carryfliptile",
            "panel_carryspan",
            "offset",
        ):
            with self.assertRaises(ValueError):
                pairing.check_target(key)
        for mode in pairing.ELIGIBLE:
            for args in [(1, None), (None, 1), (1, 1)]:
                with self.assertRaises(ValueError):
                    pairing.check_target("panel_" + mode, *args)


if __name__ == "__main__":
    unittest.main()
