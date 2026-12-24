"""Mutation tests for the independent site-loss checker. Requires no CAD tools."""

import json
import unittest
from copy import deepcopy

from . import capacity as c
from . import verify as v


class SiteLoss(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(c.REPORT.read_bytes())

    def test_grid(self):
        self.assertEqual(c.snapshot(), v.points())
        self.assertEqual(
            v.verify(self.doc),
            {"1x1": 80, "1x2": 30, "2x2": 15, "six": 40, "eight": 15},
        )
        self.assertEqual(c.availability(c.snapshot(), c.panel.ADDRESSES), [417])
        self.assertEqual(c.candidate(c.snapshot()), list(c.ADDRESSES))
        self.assertEqual(c.formatted(c.report()), c.REPORT.read_bytes())

    def test_nine_bad_certificates(self):
        for edit in range(9):
            rec = deepcopy(self.doc)
            bounds = rec["bounds"]
            boxes = bounds["2x2"]
            if edit == 0:
                rec["physical"] = True
            if edit == 1:
                boxes["blocking"].pop()
            if edit == 2:
                boxes["disjoint"][-1] = boxes["disjoint"][0]
            if edit == 3:
                boxes["disjoint"][1] = boxes["disjoint"][1][:-1]
            if edit == 4:
                bounds["six"]["blocking"][-1] = bounds["six"]["blocking"][0]
            if edit == 5:
                bounds["eight"]["square_conditional_losses"]["20"] += 1
            if edit == 6:
                bounds["eight"]["minimum_loss"] -= 1
            if edit == 7:
                boxes["blocking"][0] = [0, 0]
            if edit == 8:
                rec["counts"]["1x2"]["mirrored_pairs"] += 1
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                v.verify(rec)

    def test_tight(self):
        for key, large in (("six", False), ("eight", True)):
            free = c.snapshot()
            losses = [tuple(v) for v in self.doc["bounds"][key]["blocking"]]
            self.assertIsNone(c.candidate(free - set(losses), large))
            for point in losses:
                self.assertIsNotNone(c.candidate((free - set(losses)) | {point}, large))


if __name__ == "__main__":
    unittest.main()
