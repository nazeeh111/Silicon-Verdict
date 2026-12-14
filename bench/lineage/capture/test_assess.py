"""Small constructed records test scoring before opening the new traces."""

import unittest
from copy import deepcopy
from fractions import Fraction as F

from . import assess, feedback
from . import protocol as p


class Score(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lock = p.fixed()
        cls.numeric = feedback.read()
        cls.groups = {}
        for name in feedback.launches():
            task, c, m = name.split("/")
            arms = {}
            for arm in p.ARMS:
                case = cls.lock["forecasts"][task + "_" + arm]
                bits = case["corner"][c]["bits"]["stored"]
                arms[arm] = {
                    "state": "qualified",
                    "strict": {"passes": True, "input": {"valid": True}},
                    "bits": list(bits)
                    if m in ("center", "fine")
                    else [case["new"]] * 4,
                    "arrival_relative_ps": [-20, -50, 90, 95],
                    "delay_ps": [500, 510, 530, 580],
                }
            cls.groups[name] = arms

    def summarize(self, data):
        return assess.analyze(data, self.lock, self.numeric)

    def test_intact(self):
        outcome = self.summarize(self.groups)
        self.assertEqual(outcome["eligible_of_12"], 12)
        self.assertFalse(outcome["physical"])
        table = outcome["scores"]
        self.assertEqual(table["all_corners_of_4"], 4)
        self.assertEqual(table["separate_cases"], 12)
        for rule, val in table["predictions"].items():
            if rule == "reverse":
                expected = (0, 0)
            elif rule in ("all_old", "all_new"):
                expected = (24, 0)
            else:
                expected = (48, 12)
            self.assertEqual(
                (val["correct_bits_of_48"], val["exact_vectors_of_12"]), expected, rule
            )
        for variant in table["timing"].values():
            baseline = variant["summary"]["all"]["baseline"]
            self.assertEqual(baseline["closer_equal_farther"], [0, 48, 0])
            self.assertAlmostEqual(
                F(*baseline["exact_mae_fs"]) / 1000, baseline["MAE_ps"]
            )

    def test_partial(self):
        d = deepcopy(self.groups)
        d.pop("sub/tt/center")
        score = self.summarize(d)
        self.assertIsNone(score["scores"])
        self.assertFalse(score["complete"])
        self.assertEqual(score["eligible_of_12"], 10)
        d["sub/tt/wide"].pop("graph")
        with self.assertRaises(ValueError):
            self.summarize(d)

    def test_bad_controls(self):
        for k, key, val in (
            ("sub/tt/wide", "state", "unqualified"),
            ("sub/tt/initial", "delay_ps", [505.01, 510, 530, 580]),
            ("sub/tt/center", "strict", {"passes": True, "input": {"valid": False}}),
            ("sub/tt/fine", "strict", {"passes": False, "input": {"valid": True}}),
            ("sub/tt/fine", "bits", [1, 1, 1, 0]),
        ):
            d = deepcopy(self.groups)
            d[k]["graph"][key] = val
            score = self.summarize(d)
            self.assertEqual(score["eligible_of_12"], 11)
            result = score["scores"]
            self.assertEqual(result["all_corners_of_4"], 3)
            self.assertEqual(result["predictions"]["stored"]["correct_bits_of_48"], 44)
            for variant in result["timing"].values():
                self.assertIsNone(variant["summary"]["all"])
                self.assertIsNone(variant["summary"]["sub"])
                self.assertEqual(variant["summary"]["fir35"]["corner"]["count"], 24)

    def test_copy_split(self):
        d = deepcopy(self.groups)
        for m in ("center", "fine"):
            d["fir35/ss/" + m]["conventional"]["bits"][0] ^= 1
        out = self.summarize(d)["scores"]
        self.assertEqual(out["split_cases"], 1)
        self.assertEqual(out["separate_cases"], 11)
        self.assertEqual(out["predictions"]["stored"]["correct_bits_of_48"], 47)
        self.assertEqual(out["all_corners_of_4"], 3)

    def test_signed_and_exact(self):
        self.assertEqual(
            [feedback.measured_fs(z) for z in (-0.0015, -0.0005, 0.0025, 0.0035)],
            [-2, 0, 2, 4],
        )

        def cell(delta):
            return {"errors_fs": {"baseline": [2, 1], "model": [delta, 2]}}

        totals = assess.summarize(
            {"a": [cell(3)] * 4, "b": [cell(-4), cell(-8), cell(-6), cell(-2)]}, "model"
        )
        self.assertEqual(totals["exact_mae_fs"], [2, 1])
        self.assertEqual(totals["mean_error_ps"], -0.0005)
        self.assertEqual(totals["closer_equal_farther"], [5, 1, 2])
        self.assertEqual(totals["leave_case_out_ps"], [0.0015, 0.0025])
