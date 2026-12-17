"""Negative controls for a four-run extraction block."""

import unittest
from collections import Counter

from characterization.shuttle27 import contrast as c


class Balance(unittest.TestCase):
    def test_balance(self):
        self.assertEqual(
            [c.order("four", k) for k in c.KINDS], ["ABBA", "BAAB", "ABBA"]
        )
        for kind in c.KINDS:
            for i in range(4):
                self.assertNotEqual(
                    c.order("four", kind)[i], c.order("exchange4", kind)[i]
                )
            for mode in c.process.LAYOUTS:
                label = c.order(mode, kind)
                self.assertEqual(sum(i for i, v in enumerate(label) if v == "A"), 3)
                self.assertEqual(label.count("A"), 2)
                self.assertEqual(len(label), 4)
        with self.assertRaises(ValueError):
            c.order("four", "control")

    def test_preserve_multiplicity_and_sign(self):
        first = Counter(["cap A B 1", "cap A B 1", "cap B A -1", "cap A C 0", "port X"])
        second = Counter(["cap A B 1", "cap A C 0", "cap A B 0", "port X"])
        case = c.patch(first, second)
        self.assertEqual(c.restore(first, case), second)
        self.assertEqual(case["drop"], ["cap A B 1", "cap B A -1"])
        for bad in (
            {"drop": ["cap A B 1"] * 3, "add": []},
            {"drop": ["port X"], "add": ["port X"]},
            {"add": ["z", "a"], "drop": []},
            {"add": []},
        ):
            with self.assertRaises(ValueError):
                c.restore(first, bad)
        readings = [
            {"extraction_sha256": n, "text_sha256": 0, "spice_cap_sha256": 1}
            for n in (1, 2, 2, 1)
        ]
        d = c.contrast("ABBA", readings, [first, second, second, first])
        self.assertEqual(
            d["distance"],
            {"within": {"A": 0, "B": 0}, "across": [3] * 4, "across_minus_within": "3"},
        )
        self.assertEqual(d["pairs"]["01"]["changed_sums"], 0)
        self.assertEqual(d["pairs"]["01"]["caps"], [2, 2, 1])
        self.assertEqual((d["unique_ext"], d["unique_spice"]), (2, 1))

    def test_contrast_direction_and_scale(self):
        pairs = {
            str(i) + str(j): {"caps": [0, 99, v]}
            for (i, j), v in zip(c.PAIRS, [0, 2, 3, 2, 1, 0], strict=True)
        }
        self.assertEqual(
            c.distance("BAAB", pairs),
            {
                "within": {"B": 3, "A": 2},
                "across": [0, 2, 1, 0],
                "across_minus_within": "-7/4",
            },
        )
        del pairs["12"]
        with self.assertRaises(ValueError):
            c.distance("BAAB", pairs)
