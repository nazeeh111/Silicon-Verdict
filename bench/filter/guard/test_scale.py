"""Boundary and integrity tests for error coupling and least evidence."""

import copy
import unittest
from fractions import Fraction as Q

import certify
import inspect_scale

HEADER = "design,job,effort,period\n"
BASIC = HEADER + "A,x,1,100\nA,y,1,99\nB,x,5,101\nB,y,4,100\nB,z,3,101\n"


class ScaleTests(unittest.TestCase):
    def calculate(self, raw=BASIC, lim=0, e=0, r=0, split=False, force=None):
        args = (lim, e, r, split, force)
        doc = certify.make(raw, *args)
        self.assertEqual(inspect_scale.verify(raw, doc, *args), doc["choice"])
        return doc

    def test_aligned_and_separate(self):
        result = self.calculate(r=50_000)
        self.assertEqual(result["choice"], "A")
        self.assertEqual(result["keep"]["B"], ["x", "y"])
        row = result["candidates"]["A"]
        self.assertEqual((row["jobs"], row["effort"]), (4, 11))
        self.assertEqual(
            row["common_radius"],
            {"fraction": "1", "max_integer_ppm": 999999, "inclusive": False},
        )
        self.assertEqual(row["local_radius"]["fraction"], "1/201")
        self.assertEqual(row["local_radius"]["max_integer_ppm"], 4975)
        self.assertEqual(self.calculate(e=4975, r=50_000)["choice"], "A")
        self.assertIsNone(self.calculate(e=4976, r=50_000)["choice"])
        other = self.calculate(r=50_000, split=True)
        self.assertEqual(other["status"], "abstain")
        loss = Q(100 * 105, 101 * 95) - 1
        self.assertEqual(Q(other["candidates"]["A"]["excess"]), loss)
        self.assertEqual(other["candidates"]["A"]["witness_rival_case"], ["B", "x"])
        self.assertEqual(
            other["candidates"]["A"]["common_radius"]["max_integer_ppm"], 4975
        )

    def test_far_apart_and_early_cutoff(self):
        exact = self.calculate()
        self.assertEqual(exact["keep"]["B"], ["z"])
        self.assertEqual(exact["candidates"]["A"]["effort"], 5)
        revised = self.calculate(BASIC.replace("3,101", "14,112"), r=50_000)
        self.assertEqual(revised["keep"]["B"], ["x", "y"])
        cheap = self.calculate(BASIC.replace("3,101", "1,112"), r=50_000)
        self.assertEqual(cheap["keep"]["B"], ["z"])
        partial = self.calculate(BASIC.replace("3,101", "3,"), r=50_000)
        self.assertEqual(partial["keep"]["B"], ["x", "y"])
        self.assertTrue(partial["candidates"]["B"]["unbounded"])
        failure = self.calculate(BASIC.replace("4,100", "4,"), r=50_000)
        self.assertIsNone(failure["choice"])
        self.assertTrue(failure["minimum_limit_ppm"] > 0)
        self.assertEqual(failure["candidates"]["A"]["witness_rival_case"], ["B", "y"])

    def test_prices_and_ties(self):
        table = HEADER + "Direct,A,1,101\nFold,B,1,100\nFold,C,99,80\n"
        self.assertEqual(self.calculate(table, 10000)["choice"], "Direct")
        self.assertEqual(self.calculate(table, 9999)["choice"], "Fold")
        self.assertIsNone(self.calculate(table, 9999, force="Direct")["choice"])
        same = HEADER + "Z,F,1,100\nY,F,1,100\n"
        self.assertEqual(self.calculate(same, r=999999)["choice"], "Z")
        self.assertIsNone(self.calculate(same, e=1, r=999999)["choice"])
        different = same.replace("Y,F", "Y,f")
        self.assertIsNone(self.calculate(different, r=1)["choice"])

    def test_no_evidence(self):
        raw = HEADER + "D,a,1,2\nT,a,1,\n"
        doc = self.calculate(raw, 10_000_000)
        self.assertEqual(doc["status"], "abstain")
        self.assertIsNone(doc["minimum_limit_ppm"])
        self.assertEqual(doc["candidates"]["D"]["unobserved_rivals"], ["T"])
        self.assertEqual(doc["candidates"]["T"]["unfinished"], ["a"])
        with self.assertRaises(ValueError):
            self.calculate(raw, r=1000000)
        with self.assertRaises(ValueError):
            self.calculate(raw, e=True)
        with self.assertRaises(ValueError):
            self.calculate(raw, force="Who")

    def test_corruption(self):
        report = self.calculate(r=50000)
        for key in report:
            test = copy.deepcopy(report)
            test[key] = None if test[key] is not None else False
            with self.subTest(key=key), self.assertRaises(ValueError):
                inspect_scale.verify(BASIC, test, 0, 0, 50000)
        with self.assertRaises(ValueError):
            inspect_scale.verify(BASIC, report, 0, 0, 50000, True)
        for entry in report["candidates"]:
            for key in report["candidates"][entry]:
                test = copy.deepcopy(report)
                test["candidates"][entry][key] = "changed"
                with self.assertRaises(ValueError):
                    inspect_scale.verify(BASIC, test, 0, 0, 50000)
        for code in ("x", "y"):
            test = copy.deepcopy(report)
            test["keep"]["B"].remove(code)
            with self.assertRaises(ValueError):
                inspect_scale.verify(BASIC, test, 0, 0, 50000)


if __name__ == "__main__":
    unittest.main()
