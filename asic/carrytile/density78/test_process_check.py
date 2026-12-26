"""Reject planted changes to signoff evidence and search stopping times."""

import unittest

from . import process_check as P


class Rejection(unittest.TestCase):
    def test_both_outcomes(self):
        for mode, pin in P.PINS.items():
            _, doc, sel = P.load(P.delivery, mode, pin, P.SOURCE)
            value = P.validate(doc, sel, P.delivery, mode)
            passed = mode == "carrybase"
            self.assertEqual(value >= P.LIMIT, passed)
            check = doc["layouts"]["filler"]
            self.assertEqual(check["drc"]["markers"], int(not passed))
            for group, k, v in (
                (doc, "integrated", True),
                (check["devices"]["width"], "match", True),
                (check["drc"], "runner_exit", int(passed)),
                (doc["networks"]["drawing"], "capacitors", 1),
            ):
                prior = group[k]
                group[k] = v
                with self.assertRaises(ValueError):
                    P.validate(doc, sel, P.delivery, mode)
                group[k] = prior
            metal = sel["copy"]["layers"]["M2"]
            if passed:
                metal["trace"]["line"] = [[0, 0, 1, 1, 0, 0]]
            else:
                metal["trace"]["patches"].pop()
            with self.assertRaises(ValueError):
                P.endpoint(sel)
