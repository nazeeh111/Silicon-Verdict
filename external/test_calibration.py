"""Test the external case-study reader and the boundary to SV1."""

from copy import deepcopy
from fractions import Fraction as F
import json
import sys
import unittest
from unittest.mock import patch
import calibration as cal

sys.path.insert(0, str(cal.ROOT))
from bench.model import check_prediction


class Examples(unittest.TestCase):
    def test_source_gates(self):
        data = json.loads((cal.HERE / "pad-counts.json").read_text())
        missing = deepcopy(data)
        missing["capture"][1]["pad_counts_1s"]["101"] = 0
        outcome = cal.oscillator(missing)["oscillators"]["101"]
        self.assertIsNone(outcome["readbacks"]["alone"]["median_hz"])
        self.assertIsNone(outcome["joint_rate_change_fraction"])
        bad = deepcopy(data)
        bad["capture"][0]["pad_counts_1s"]["101"] = 1
        with self.assertRaises(ValueError):
            cal.oscillator(bad)
        with self.assertRaises(ValueError):
            cal.oscillator(data | {"capture": data["capture"][:-1]})

    def test_holdout_isolation(self):
        rows = cal.points()
        a = cal.temperature()
        for i, r in enumerate(rows):
            if i not in cal.TRAIN:
                r["ref_c"] = str(float(F(r["ref_c"]) + 100))
        with patch.object(cal, "points", return_value=rows):
            b = cal.temperature()
        for model in ("affine", "quadratic"):
            x, y = a["models"][model], b["models"][model]
            self.assertEqual(x["loo_mae_c"], y["loo_mae_c"])
            self.assertEqual(x["choice"], y["choice"])
            self.assertNotEqual(x["scores"], y["scores"])
            for channel in ("GR06_c", "GR07_c"):
                self.assertEqual(
                    [r[channel] for r in x["held"]], [r[channel] for r in y["held"]]
                )

    def test_exclusion(self):
        public = json.loads(cal.OUTPUT.read_text())
        self.assertIs(public["eligible_for_project_learning"], False)
        for evidence in ("fixture", "asic_silicon"):
            with self.assertRaises((ValueError, KeyError)):
                check_prediction(public, evidence)


if __name__ == "__main__":
    unittest.main()
