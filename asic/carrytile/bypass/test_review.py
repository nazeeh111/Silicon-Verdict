"""Recreate the ranking from retained decimal reports and inject wrong results."""

import json
import tempfile
import unittest
import zlib
from pathlib import Path

from . import counterpart, review

ROOT = review.HOME / "timing"


class Timing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = review.read((ROOT / "endpoints.csv.z").read_bytes())

    def test_original_forecasts(self):
        scores = review.run(ROOT, False, False)
        self.assertEqual(scores["path_rows"], 7680)
        self.assertFalse(scores["typical_joint_prediction_met"])
        self.assertEqual(scores["typical_matches"], 2)
        self.assertEqual(scores["typical_total_excess_fs"], 248008)
        for mode, corners in scores["scores"].items():
            order, variant = review.project.split(mode)
            for c, score in corners.items():
                self.assertEqual(score["contrary_end_directions"], [0] * 4)
                self.assertEqual(
                    score["default_minus_neural_fs"],
                    counterpart.SEEN[order][c][1 if variant == "tagged" else 2],
                )
                self.assertEqual(score["over_50ps"], order == "carryfliptile")

    def test_single_precision_difference(self):
        a, b, s = "4.92055143e-08", "1.25029757e-07", "7.58242464e-08"
        self.assertEqual(review.reconstruct(a, b, s), 49175754)
        with self.assertRaisesRegex(ValueError, "inconsistent reported slack"):
            review.reconstruct(a, b, "7.58242535e-08")
        with self.assertRaisesRegex(ValueError, "invalid time"):
            review.reconstruct("NaN", b, s)

    def test_reject_duplicate_path_and_relabelled_delay(self):
        mode, c = self.rows[0][:2]
        original = self.rows[:640]
        with self.assertRaisesRegex(ValueError, "identities"):
            review.evaluate(mode, c, original[1:] + original[:1])
        changed = list(original)
        changed[0] = (*changed[0][:-1], changed[0][-1] - 1)
        with self.assertRaisesRegex(ValueError, "period"):
            review.evaluate(mode, c, changed)
        with self.assertRaisesRegex(ValueError, "endpoint stream"):
            review.read(zlib.compress(review.encode(original)) + b"x")

    def test_detect_selector_fault(self):
        rows = [r for r in self.rows if r[:2] == ("carrytile-matched", "tt")]
        i = next(i for i, r in enumerate(rows) if r[2] == "bypass-2" and r[4] == 1)
        row = rows[i]
        rows[i] = (*row[:6], 1 - row[6], *row[7:])
        score = review.evaluate("carrytile-matched", "tt", rows)
        self.assertEqual(score["contrary_end_directions"], [0, 0, 1, 0])

    def test_report_cannot_be_relabelled_as_silicon(self):
        receipt = json.loads((ROOT / "carrytile.json").read_bytes())
        receipt["physical"] = True
        with self.assertRaises(ValueError):
            review.check_header("carrytile", receipt)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            for file in ROOT.iterdir():
                if file.name in {
                    "comparison.json",
                    "endpoints.csv.z",
                    "carrytile.json",
                    "carryfliptile.json",
                }:
                    (folder / file.name).write_bytes(file.read_bytes())
            fake = folder / "comparison.json"
            fake.write_bytes(
                fake.read_bytes().replace(b'"physical": false', b'"physical": true')
            )
            with self.assertRaisesRegex(ValueError, "retained comparison"):
                review.run(folder, False, False)


if __name__ == "__main__":
    unittest.main()
