"""Decision, rank and censoring checks including exact ties and excluded layouts."""

import unittest
from fractions import Fraction

from . import measure


class Sensitivity(unittest.TestCase):
    def test_boundary(self):
        for sign in (-1, 1):
            self.assertEqual(measure.sign(75000, 75000 + sign * 50000, 50000), 0)
            self.assertEqual(measure.sign(75000, 75000 + sign * 50001, 50000), -sign)
        self.assertEqual(measure.relation(-1, 1), "reversed")
        self.assertEqual(measure.relation(-1, 0), "outcome_tie")
        self.assertEqual(measure.relation(0, 0), "both_tie")
        self.assertEqual(measure.relation(0, None), "unresolved")

    def test_choice_censoring(self):
        self.assertEqual(measure.loss(80, [60, 80, 99]), ("exact", Fraction(1, 3)))
        self.assertEqual(
            measure.loss(80, [60, 80, None]), ("lower_bound", Fraction(1, 3))
        )
        self.assertEqual(measure.loss(None, [60, None]), ("unresolved", None))
        with self.assertRaises(ValueError):
            measure.loss(12, [60, 80, None])

    def test_sides(self):
        data = {"sides": {}, "net_audit": {}}
        for side, req in (("left", 1500000), ("right", 1700000)):
            data["sides"][side] = {
                "issues": ["sta_exceptions"],
                "views": {k: {"period_fs": req} for k in ("tt", "ff", "ss")},
            }
            data["net_audit"][side] = {"issues": []}
        self.assertIsNone(measure.views(data, "literal")[measure.PRIMARY])
        self.assertEqual(measure.views(data, "connected")[measure.PRIMARY], 1700000)
        data["net_audit"]["right"]["issues"].append("antenna")
        values = measure.views(data, "connected")
        self.assertEqual(values["tt", "left"], 1500000)
        self.assertIsNone(values["tt", "right"])
        self.assertIsNone(values[measure.PRIMARY])
        self.assertIsNone(
            measure.views({"error": "intentional"}, "connected")[measure.PRIMARY]
        )
