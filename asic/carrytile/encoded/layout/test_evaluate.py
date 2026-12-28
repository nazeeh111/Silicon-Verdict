"""Exact positive and negative controls for the prospective estimator."""

import csv
import io
import json
import unittest
from fractions import Fraction

from . import evaluate as score
from . import forecast as f
from . import stage


class Score(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, slots = f.inputs()
        # Fixture only. Substitute historical E outcomes identically across
        # widths, so the matched-transfer rule must have zero error.
        cls.grid = {
            (m, t): {
                key: slots[stage.split(m)[0], "matched", t, *key] for key in score.PINS
            }
            for m in stage.MODES
            for t in f.CORNERS
        }
        cls.doc, cls.rows = score.analyze(cls.grid)

    def test_exact_fixture(self):
        table = list(csv.DictReader(io.StringIO(self.rows.decode())))
        self.assertEqual(len(table), 1188)
        for mode in stage.MODES:
            for t in f.CORNERS:
                info = self.doc["layouts"][mode + "/" + t]
                for obj in ("uniform", "equal"):
                    case = info[obj]
                    self.assertEqual(case["reversed"], "0")
                    self.assertEqual(case["target_changed"], "0")
                    current = case["rules"]["matched"]
                    self.assertEqual(current["mae_fs"], "0")
                    self.assertEqual(current["selectable_excess_fs"], "0")
                    self.assertEqual(current["whole_excess_fs"], "0")
                    self.assertEqual(
                        Fraction(case["negative"])
                        + Fraction(case["tie"])
                        + Fraction(case["positive"]),
                        1,
                    )
                small = [r for r in table if r["layout"] == mode and r["corner"] == t]
                self.assertEqual(sum(int(r["cases"]) for r in small), 2**65)
                self.assertEqual(
                    Fraction(
                        sum(int(r["cases"]) * int(r["gap_fs"]) for r in small), 2**65
                    ),
                    Fraction(info["uniform"]["actual_gap_fs"]),
                )
        self.assertFalse(self.doc["hypotheses"]["calibrated_lower_mae"])

    def test_known_specialized_mask(self):
        saved = json.loads((stage.HERE.parent / "records/specific.json").read_bytes())[
            "optimal"
        ][0]
        self.assertEqual(
            [int(x, 16) for x in saved["masks"]], list(score.MASKS["fitted"])
        )
        for t in f.CORNERS:
            for w in f.WIDTHS:
                coverage = self.doc["coverage"][f"{w}/{t}"]["fitted"]
                self.assertEqual(
                    Fraction(coverage["fraction"][-1]),
                    Fraction(saved["conditional_coverage"][t]),
                )
                self.assertTrue(coverage["met"])
        self.assertEqual(score.probability([5, 5, 5, 5], [0, 0, 0, 0]), Fraction(1, 2))
        self.assertEqual(score.probability([0, 1, 2, 3], [1, 0, 0, 0]), Fraction(1, 8))
        self.assertEqual(score.probability([0, 1, 2, 3], [1, 2, 4, 8]), 1)

    def test_tie_and_missing_classes(self):
        byslot = dict.fromkeys(score.PINS, 2000)
        self.assertEqual(score.selection(byslot, 1, 32), ((2000, 31), (2000, 31)))
        self.assertEqual(score.selection(byslot, 0, 7), ((2000, 7), (2000, 7)))
        self.assertEqual(
            [score.loss(*x) for x in ((0, 3), (0, -3), (1, -3), (-1, 3), (1, 0))],
            [3, 0, 3, 3, 0],
        )
        with self.assertRaisesRegex(ValueError, "incomplete classes"):
            score.score({}, "uniform")
        with self.assertRaisesRegex(ValueError, "incomplete score grid"):
            score.analyze(dict(list(self.grid.items())[1:]))
        del byslot[0, 1, 31, 0]
        with self.assertRaisesRegex(ValueError, "all directional"):
            score.panel("carrytile-f0", "tt", byslot, None, None, None)

    def test_sign_and_objective(self):
        rows = {}
        for c, k in f.CLASSES:
            delta = 100 if k < 2 else -100
            pred = {
                **dict.fromkeys(f.METHODS, Fraction(0)),
                "always_direct": -1,
                "always_neural": 1,
            }
            rows[c, k] = {
                "gap": delta,
                "history": -delta,
                "bits": (0, 0),
                "old_bits": (0, 0),
                "direct": 1000 + delta,
                "neural": 1000,
                "forecasts": pred,
            }
        a = score.score(rows, "uniform")
        b = score.score(rows, "equal")
        self.assertEqual(a["actual_gap_fs"], "50")
        self.assertLess(Fraction(b["actual_gap_fs"]), 0)
        self.assertEqual(a["rules"]["matched"]["whole_excess_fs"], "50")
        self.assertEqual(a["rules"]["matched"]["selectable_excess_fs"], "75")
        self.assertEqual(a["rules"]["always_neural"]["selectable_excess_fs"], "25")
        self.assertEqual(a["reversed"], "1")
        self.assertEqual(a["strict_reversed"], "0")


if __name__ == "__main__":
    unittest.main()
