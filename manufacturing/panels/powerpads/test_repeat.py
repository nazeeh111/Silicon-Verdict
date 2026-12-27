"""Exercise raw-unit handling and corrupt the actual paired software replay."""

import copy
import unittest
from collections import Counter
from fractions import Fraction

from . import check_repeat as audit


class Repeat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.receipt = audit.read()
        cls.refs = audit.paired.references()

    def test_original(self):
        summary = audit.run()
        for key, expected in (
            ("bare", (45, 21035, 20990, 4464)),
            ("filled", (36, 20884, 20848, 4456)),
        ):
            group = summary["blocks"][key]
            self.assertEqual(
                (group["max_within"], group["min_between"], group["gap"]), expected[:3]
            )
            self.assertTrue(all(group["predictions"].values()))
            for pos, entry in group["pairs"].items():
                if pos in group["within"]:
                    self.assertEqual((entry["terms"], entry["other"]), (0, 0))
                    self.assertTrue(entry["same_spice"])
                else:
                    self.assertEqual(entry["terms"], expected[3])
                    self.assertEqual(
                        Fraction(entry["delta_fF"]), Fraction(audit.DELTA[key])
                    )
                    self.assertFalse(entry["same_spice"])

    def test_preserve_failures(self):
        x = copy.deepcopy(self.refs["bare"])
        x["A"]["text_sha256"] = "0" * 64
        result = audit.summarize("bare", self.doc["blocks"]["bare"], x)
        self.assertFalse(result["predictions"]["prior"])
        self.assertEqual(
            [v["text"] for v in result["vs_prior"]], [False, True, True, False]
        )
        self.assertTrue(result["predictions"]["export_repeat"])
        x = copy.deepcopy(self.doc["blocks"]["filled"])
        for i in (0, 3):
            x["export"]["printed_fF"][i] = "18709.44458"
        result = audit.summarize("filled", x, self.refs["filled"])
        self.assertFalse(result["predictions"]["delta"])
        self.assertTrue(result["predictions"]["export_repeat"])

    def test_corruptions(self):
        for k, op in enumerate(
            (
                lambda doc: doc.update(approved=True),
                lambda doc: doc.update(order={"bare": "BAAB", "filled": "ABBA"}),
                lambda doc: doc["blocks"].pop("filled"),
                lambda doc: doc["blocks"]["bare"]["export"]["terms"].pop("23"),
                lambda doc: doc["blocks"]["bare"]["intermediate"]["pairs"]["01"].update(
                    caps=[0, 0, 0]
                ),
                lambda doc: doc["blocks"]["filled"]["intermediate"]["readings"][
                    1
                ].update(gds="0" * 64),
                lambda doc: doc["blocks"]["filled"]["export"]["terms"].update(
                    {"12": [1, 1]}
                ),
            )
        ):
            doc = copy.deepcopy(self.doc)
            op(doc)
            with self.subTest(k=k), self.assertRaises(ValueError):
                audit.check(doc, self.receipt)
        receipt = copy.deepcopy(self.receipt)
        receipt["manifest"]["files"].popitem()
        with self.assertRaises(ValueError):
            audit.scope(receipt)

    def test_units(self):
        terms = Counter({"a b 3f": 2, "a b -4e-3p": 1, "c d 7a ; **FLOATING": 3})
        self.assertEqual(audit.total(terms), Fraction(2021, 1000))
        with self.assertRaises(ValueError):
            audit.total({"x y 1chips": 1})
        with self.assertRaises(ValueError):
            audit.total({"x y 1p": -1})


if __name__ == "__main__":
    unittest.main()
