"""Independent load magnitude and enclosure controls."""

import unittest
from fractions import Fraction

from . import read_loads as reader


class Loads(unittest.TestCase):
    def test_boundary(self):
        data = {
            "at": (1000000, -1000000, 1000000),
            "just_below": (-1000000, 999999, 999999),
            "undecided": (1000000, -1000000, 0),
            "zero": (1, 0, 0),
        }
        expected = {
            "manual_by_strict": [[0, 0, 1], [0, 0, 0], [2, 1, 0]],
            "count": 4,
            "opposite": 3,
            "opposite_certified": 2,
            "zero_change": 1,
        }
        report = reader.recount(data, expected)
        self.assertEqual(report["counts"][reader.THRESHOLDS.index("0.001")], [2, 1])
        self.assertEqual(Fraction(report["median_min_fF"]), Fraction(1, 1000))
        with self.assertRaisesRegex(ValueError, "enclosure"):
            reader.recount({**data, "at": (1000000, -1000000, 1000001)}, expected)

    def test_mismatch(self):
        row = {"bare": "1", "filler": "0", "difference": "-1"}
        bounds = {
            "bare_lo": 1,
            "bare_hi": 2,
            "filler_lo": 0,
            "filler_hi": 1,
            "filler_change_lo": -2,
            "filler_change_hi": 0,
        }
        self.assertEqual(reader.column(row, bounds), (1, -1, 0))
        with self.assertRaisesRegex(ValueError, "difference bounds"):
            reader.column(row, {**bounds, "filler_change_hi": -1})
        with self.assertRaisesRegex(ValueError, "inconsistent load"):
            reader.column({**row, "difference": "1"}, bounds)
        sample = {"n": ("pin", 7, 3, 1)}
        with self.assertRaisesRegex(ValueError, "physical coordinate"):
            reader.pair(sample, {"n": ("pin", 8, 3, 1)})
        with self.assertRaisesRegex(ValueError, "unrecognized file"):
            reader.verify(b"edited", reader.RECEIPTS)

    def test_actual(self):
        result = reader.recover()
        self.assertFalse(result["physical"])
        self.assertEqual(
            result["all"]["counts"],
            [[303, 292], [289, 283], [225, 224], [117, 117], [17, 17], [0, 0]],
        )
        self.assertEqual(result["excluding_reduced_margin"]["counts"][-2], [13, 13])
        for m, expected in [("carrytile", 8), ("carryfliptile", 6)]:
            cases = result["layouts"][m]["inputs"]
            self.assertEqual(set(cases), {"7FFFFFFF", "FFFFFFFF"})
            for case in cases.values():
                self.assertEqual(
                    case["union"]["counts"][3:5], [[expected, expected], [0, 0]]
                )


if __name__ == "__main__":
    unittest.main()
