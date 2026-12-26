"""Use all observed paths and challenge terminal, interval and count identities."""

import unittest

from . import verify_loads as V


class Compare(unittest.TestCase):
    def setUp(self):
        self.rec = V.receipt()

    def test_totals(self):
        groups = []
        for mode in V.stage.MODES:
            raw = V.files(self.rec, mode)
            data, summary = V.result(mode, raw)
            self.assertTrue(summary["two_signs"])
            self.assertLess(min(data.values()), 0)
            self.assertGreater(max(data.values()), 0)
            groups.extend(data.values())
        self.assertEqual(
            (
                len(groups),
                sum(v > 0 for v in groups),
                sum(v == 0 for v in groups),
                sum(v < 0 for v in groups),
            ),
            (948, 192, 49, 707),
        )
        self.assertEqual(
            (sum(v >= 10**7 for v in groups), sum(v <= -(10**7) for v in groups)),
            (65, 363),
        )

    def test_unmatched_net_or_contradiction(self):
        raw = V.files(self.rec, "carrybase")
        a, b = (V.table(raw[k + ".csv"]) for k in ("exact", "signals"))
        for k, w in (
            ("signal", "incorrect"),
            ("data", "0"),
            ("bare_hi", "0"),
            ("filler_flux_lo", "10000000000000000"),
            ("filler_change_hi", "-100000000000000"),
        ):
            wrong = [{**b[0], k: w}, *b[1:]]
            with self.assertRaises(ValueError):
                V.enclosures(a, wrong)
        with self.assertRaises(ValueError):
            V.enclosures(a, b[1:])
        with self.assertRaises(ValueError):
            V.enclosures(a, list(reversed(b)))
