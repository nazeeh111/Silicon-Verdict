"""Synthetic masks isolate denominator, controls and class handling."""

import unittest
from copy import deepcopy

from . import assess, records
from . import protocol as p


class Results(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = p.fixed()
        cls.data = {}
        for tag in records.launches():
            c, s = tag.split("/")
            cases = {}
            for name in p.STIMULI:
                case = cls.plan["cases"][name]
                want = case["corner"][c]["bits"]["target"]
                bits = list(want)
                if s in ("wide", "initial") or s.startswith("midpoint"):
                    bits = [case["new"]] * 4
                if s.startswith("subtract"):
                    bits.reverse()
                cases[name] = {
                    "bits": bits,
                    "state": "qualified",
                    "delay_ps": [15, 17, 12, 14],
                    "strict": {"input": {"valid": True}, "passes": True},
                }
            cls.data[tag] = cases

    def test_comparisons(self):
        result = assess.score(self.data, self.plan)
        self.assertTrue(result["complete"])
        self.assertFalse(result["physical"])
        self.assertEqual(result["decision"], "HOLD")
        table = result["scores"]["summary"]
        self.assertEqual([table[k]["cells_of_6"] for k in p.POLICIES], [0, 6, 0])
        self.assertEqual(
            [table[k]["correct_bits_of_24"] for k in p.POLICIES], [12, 24, 0]
        )
        self.assertEqual([table[k]["protected_of_6"] for k in p.POLICIES], [6, 0, 0])
        self.assertEqual(table["subtract"]["lost_control_guards"], ["stored/ff"])
        self.assertEqual(table["scale"]["across_corners_of_2"], 2)
        pair = result["scores"]["paired"]
        self.assertEqual(pair["subtract-scale"]["loss"], pair["scale-subtract"]["win"])
        self.assertEqual(len(pair["scale-midpoint"]["win"]), 6)
        self.assertEqual(len(pair["subtract-midpoint"]["neither"]), 6)

    def test_missing(self):
        records = deepcopy(self.data)
        records.pop("ss/subtract-fine")
        result = assess.score(records, self.plan)
        self.assertFalse(result["complete"])
        self.assertIsNone(result["scores"])
        records["tt/midpoint"].pop("stored")
        with self.assertRaises(ValueError):
            assess.score(records, self.plan)

    def test_failure(self):
        for mode, eligible in (
            ("wide", [5, 5, 5]),
            ("initial", [5, 5, 5]),
            ("scale-fine", [6, 5, 6]),
        ):
            records = deepcopy(self.data)
            records["tt/" + mode]["executed"]["strict"]["passes"] = False
            d = assess.score(records, self.plan)["scores"]["summary"]
            self.assertEqual([d[k]["eligible_of_6"] for k in p.POLICIES], eligible)
            self.assertEqual(d["scale"]["cells_of_6"], 5)
            self.assertEqual(d["scale"]["correct_bits_of_24"], 20)
            self.assertEqual(d["scale"]["across_corners_of_2"], 1)

    def test_integration(self):
        obs = deepcopy(self.data)
        obs["tt/scale"]["stored"]["bits"][1] ^= 1
        o = assess.score(obs, self.plan)["cases"]["scale"]["stored/tt"]
        self.assertEqual(o["category"], "unqualified")
        obs["tt/scale-fine"]["stored"]["bits"][1] ^= 1
        o = assess.score(obs, self.plan)["cases"]["scale"]["stored/tt"]
        self.assertEqual(o["category"], "split")
        self.assertFalse(o["success"])
        self.assertEqual(o["correct_bits"], 3)
