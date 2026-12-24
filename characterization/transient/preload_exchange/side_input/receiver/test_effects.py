"""Regression tests for censoring, time interpolation, factors and provenance."""

import unittest
from copy import deepcopy
from fractions import Fraction as F

from manufacturing.records import digest, formatted

from . import effects, exact, export, verify


class Receiver(unittest.TestCase):
    def test_interaction(self):
        # Known conditional effects with an interaction.
        stages = {"00": 110, "10": 115, "01": 120, "11": 132, "r0": 113, "r1": 127}
        report = effects.decompose(stages)
        self.assertEqual(report["shape_at_slew"], [-5, -12])
        self.assertEqual(report["slew_at_shape"], [-10, -17])
        self.assertEqual(report["interaction"], 7)
        self.assertEqual(report["shape"], F(-17, 2))
        self.assertEqual(report["slew"], F(-27, 2))
        self.assertEqual(report["replay"], -22)
        self.assertEqual(report["ramps"], -14)
        tests = effects.compare(stages, -19, None)
        self.assertIsNone(tests["predictions"]["liberty"])
        self.assertEqual(tests["predictions"]["ramps"]["error_fs"], 5)
        self.assertEqual(tests["predictions"]["replay"]["error_fs"], -3)
        del stages["r1"]
        with self.assertRaises(ValueError):
            effects.decompose(stages)

    def test_rule(self):
        for one, half, full, winner in (
            (20, 30, True, "unresolved"),
            (21, 30, True, "replay"),
            (-22, -30, True, "ramps"),
            (-1, 30, True, "unresolved"),
            (9, 9, True, "unresolved"),
            (22, 30, False, "unresolved"),
            (100, 110, True, "replay"),
            (0, 0, True, "unresolved"),
        ):
            self.assertEqual(effects.grade(one, half, full)["winner"], winner)

    def test_no_rounding(self):
        raw = "0 0.7 0.1\n1e-15 0.4 0.2\n2e-15 0.2 0.6\n"
        data = exact.read(raw, "1", 1, 2, [0, 1], [1, 2])
        exact.check(data, 1, 2)
        self.assertEqual(F(data["interval_fs"]), F(13, 12))
        with self.assertRaises(ValueError):
            exact.read(raw, "1", 1, 2, [1, 2], [1, 2])
        with self.assertRaises(ValueError):
            exact.read(raw + "3e-15 0.2 0.3\n", "1", 1, 2, [0, 1], [1, 2])

    def test_recorded_traces(self):
        doc, result = verify.check()
        params = verify.control()
        self.assertEqual(
            export.table(doc, result).encode(),
            (verify.ex.HOME / "comparison.csv").read_bytes(),
        )
        self.assertFalse(doc["physical"])
        self.assertFalse(doc["approved"])
        self.assertEqual(len(result["pairs"]), 10)
        self.assertEqual(sum(x["rows"] for x in doc["observations"].values()), 696368)
        self.assertEqual(result["timing_sha256"], digest(formatted(doc)))
        self.assertEqual(result["decision_rule"]["winner"], "replay")
        for grid in ("one", "half"):
            for method in effects.MODELS:
                n = 0
                err = F(0)
                for name in result["common"]:
                    pair = result["pairs"][name]
                    fx = pair[grid]["contrasts_fs"]
                    self.assertEqual(F(fx["slew"]) + F(fx["shape"]), F(fx["replay"]))
                    val = pair[grid]["predictions"][method]
                    difference = F(val["estimate_fs"]) - F(
                        doc["actual"][name]["delta_fs"]
                    )
                    self.assertEqual(F(val["error_fs"]), difference)
                    self.assertEqual(F(val["absolute_fs"]), abs(difference))
                    n += 1
                    err += abs(difference)
                self.assertEqual(err / n, F(result["summary"][grid]["mae_fs"][method]))
        changed = deepcopy(params)
        changed["cases"][next(iter(changed["cases"]))]["conditional_fs"] = None
        incomplete = effects.evaluate(changed, doc["actual"], doc["intervals"])
        self.assertEqual(len(incomplete["common"]), 9)
        self.assertEqual(incomplete["decision_rule"]["winner"], "unresolved")
        for key in ("actual", "observations", "intervals"):
            changed = deepcopy(doc)
            changed[key].pop(next(iter(changed[key])))
            with self.assertRaises(ValueError):
                verify.validate(changed, params)
        broken = deepcopy(doc)
        arm = next(iter(broken["intervals"].values()))
        arm["interval_fs"] = str(F(arm["interval_fs"]) + F(1, 10**9))
        with self.assertRaises(ValueError):
            verify.validate(broken, params)
        with self.assertRaises(ValueError):
            verify.validate({**doc, "physical": True}, params)
        with self.assertRaises(ValueError):
            verify.check(fetch=True)


if __name__ == "__main__":
    unittest.main()
