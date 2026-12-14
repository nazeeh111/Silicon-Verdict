"""Falsify a rank-cost sign, aggregate and training identity on the retained designs."""

import contextlib
import unittest

from . import cost, fit


class Tests(unittest.TestCase):
    def test_loss(self):
        a = {"sta": 150, **dict.fromkeys(fit.METHODS, 80)}
        b = {"sta": 100, **dict.fromkeys(fit.METHODS, 90)}
        c = cost.compare(a, b)
        self.assertEqual(c["results"]["adjusted"]["excess_pct"], 50)
        self.assertEqual(c["results"]["scaled"]["excess_fs"], 50)
        self.assertEqual(c["results"]["rounded"]["outcome"], "reversal")
        b["scaled"] = 80
        self.assertIsNone(cost.compare(a, b)["results"]["scaled"]["excess_fs"])

    def test_tables(self):
        with contextlib.redirect_stdout(None):
            r = cost.report("sensitivity")
        self.assertEqual(r["forecast"], cost.COEFFICIENTS)
        reports = [x for v in r["results"].values() for x in v.values()]
        self.assertEqual(len(reports), 15)
        for m, expected in zip(fit.METHODS, (4, 4, 1, 1, 2), strict=True):
            reversals = 0
            for entry in reports:
                for case in entry["cases"].values():
                    a, b = case["larger"]
                    lost = (a[m] - b[m]) * (a["sta"] - b["sta"]) < 0
                    reversals += int(lost)
                    self.assertEqual(lost, case["results"][m]["outcome"] == "reversal")
            self.assertEqual(reversals, expected)
