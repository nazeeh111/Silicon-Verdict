"""Retain multiplicity, exact SI units, floating annotations and intermediate diagnostics."""

import unittest
from collections import Counter
from copy import deepcopy
from fractions import Fraction as F

from . import audit


class Networks(unittest.TestCase):
    def test_exact_values(self):
        for data, want in [
            ("0", 0),
            ("0.003p", 3),
            ("4F", 4),
            ("1A", F(1, 1000)),
            ("2.3e-09", 2300000),
            ("-.125n", -125000),
        ]:
            self.assertEqual(audit.amount_ff(data), want)
        for token in (".3pf", "2z", "1e400", "e-5", "2//3", "nan", "+-1", "1pF"):
            with self.assertRaises(ValueError):
                audit.amount_ff(token)

    def test_instances(self):
        good = ["C0 B A 10f", "C1 A B 8f ; **FLOATING", "C2 B A 10f"]
        items, marked = audit.rows(good)
        self.assertEqual(marked, 1)
        self.assertEqual(items, ["A B 8f ; **FLOATING", "B A 10f", "B A 10f"])
        self.assertEqual(
            audit.compare(Counter(items), Counter(["B A 10f", "A B 8f"])),
            {"common": 1, "removed": 2, "added": 1, "same": False},
        )
        for m in (good[0], "C1 a b 1f ; x", "R1 a b 1", "C1 a b"):
            with self.assertRaises(ValueError):
                audit.rows([good[0], m])

    def test_changes(self):
        a, b = [audit.load(tag, False, False) for tag in audit.PINS]
        self.assertEqual(audit.normalized(a), audit.normalized(b))
        self.assertNotEqual(a, b)
        x = deepcopy(b)
        x["profiles"]["filler"]["ext_counts"]["node"] += 1
        self.assertNotEqual(audit.normalized(x), audit.normalized(a))
        with self.assertRaises(ValueError):
            audit.summary(x)
        for key, val in (("physical", True), ("approved", True), ("decision", "GO")):
            with self.assertRaises(ValueError):
                audit.summary({**a, key: val})
        a["comparison"]["drawing"]["terms"]["added"] += 1
        with self.assertRaises(ValueError):
            audit.summary(a)
