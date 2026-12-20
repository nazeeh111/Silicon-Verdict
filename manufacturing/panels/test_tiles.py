"""The first six attempts determine the manual follow-up without changing the old reports."""

import unittest

from asic.carrytile import metal
from manufacturing.density import place

from . import bounds, repair, strict


class Selection(unittest.TestCase):
    def test_rule_views(self):
        self.assertEqual(place.VIEWS["combined"], (1000, 5000, 5, 420, 420))
        self.assertEqual(len(repair.TILE_REPAIR), 5)
        first = []
        for m in bounds.TILES:
            doc = metal.check(m)
            strict.eligible(m)
            area = 202080 * 154980
            self.assertLess(doc["bounds"]["strict"]["upper_nm2"] * 100, 35 * area)
            self.assertGreaterEqual(
                doc["bounds"]["manual"]["upper_nm2"] * 100, 35 * area
            )
            if doc["copy"]["rules"]["markers"]:
                first.append(m)
                self.assertEqual(repair.prior(m), doc["copy"])
                self.assertEqual(
                    repair.protocol(m)["seed"], metal.RUNS[m]["manifest_sha256"]
                )
            else:
                self.assertEqual(m, "carrybase")
                with self.assertRaises(ValueError):
                    repair.prior(m)
        self.assertEqual(tuple(first), repair.TILE_REPAIR)
