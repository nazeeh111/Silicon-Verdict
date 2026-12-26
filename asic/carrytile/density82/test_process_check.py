"""Recheck areas independently, reject a changed metal and a false clean claim."""

import unittest
from copy import deepcopy

from . import process_check as P


class Diagnostic(unittest.TestCase):
    def test_outcomes(self):
        for mode, pin in P.PINS.items():
            receipt, doc, sel = P.read(mode)
            self.assertEqual(receipt["pin"], pin)
            area = sum((u - x) * (v - y) for x, y, u, v in sel["levels"]["M2"])
            full = area + sel["original"]["metals_nm2"]["M2"]
            self.assertEqual(full, 11481667500 if mode == "carrybase" else 11072986300)
            self.assertGreater(100 * full, 35 * 202080 * 154980)
            self.assertEqual(doc["layouts"]["filler"]["drc"]["violations"], {})
            self.assertEqual(
                set(doc["layouts"]["bare"]["drc"]["violations"]),
                {"M2.j", "M3.j", "M4.j", "TM1.c"},
            )
            self.assertTrue(
                all(
                    420 <= min(x, y, 202080 - u, 154980 - v)
                    for x, y, u, v in sel["levels"]["M2"]
                )
            )
            bad = deepcopy(doc)
            bad["layouts"]["bare"]["drc"]["violations"] = {}
            with self.assertRaises(ValueError):
                P.common.validate(bad, sel, P.delivery, mode)
            sel["levels"]["M2"][0][0] += 5
            with self.assertRaises(ValueError):
                P.common.endpoint(sel)
