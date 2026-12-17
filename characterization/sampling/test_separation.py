"""Check the limits against actual clocks and deliberate changes of hypothesis."""

import json
import unittest
from fractions import Fraction as Q

from . import separation as s


def terminal(key):
    path = s.ROOT / f"four-original-{key}.json"
    return json.loads(path.read_bytes())["records"]["base"]["channels"]["clk"]["signal"]


class Separation(unittest.TestCase):
    def test_orientation_and_critical_width(self):
        x = s.certificate(terminal("b"))
        y = s.certificate(terminal("c"))
        self.assertTrue(1524 < x["period"] < 1525)
        self.assertTrue(1532 < y["period"] < Q("1532.1"))
        # The zero of the bound is exact. It is only a necessary condition.
        delta = s.T - (x["right"] + y["right"]) / 2
        self.assertGreater(delta, 0)
        eps = Q(1, 10**18)
        self.assertEqual(s.limit(x, y, delta), 0)
        self.assertEqual(s.limit(x, y, delta - eps), 2 * eps)
        self.assertEqual(s.limit(x, y, delta + eps), -2 * eps)
        self.assertLess(s.limit(x, y, s.U), 0)
        self.assertLess(s.limit(x, y, min(x["width"], y["width"])), 0)
        for a, b, u in (
            (y, x, 2),
            (x, x, 2),
            (x, y, -eps),
            (dict(x, period=s.T), y, 2),
        ):
            with self.assertRaisesRegex(ValueError, "orientation"):
                s.limit(a, b, u)

    def test_clamping(self):
        x = s.certificate(terminal("b"))
        y = s.certificate(terminal("c"))
        for u in (s.T - x["right"], Q(37)):
            self.assertEqual(s.limit(x, y, u), s.T - y["right"] - u)

    def test_invalid_crossing(self):
        wave = terminal("b")
        wave["crossings"]["51"][2] = wave["crossings"]["50"][2]
        with self.assertRaisesRegex(ValueError, "misplaced edge"):
            s.certificate(wave)
        wave = terminal("c")
        wave["crossings"]["49"].pop()
        with self.assertRaisesRegex(ValueError, "two pulses"):
            s.certificate(wave)

    def test_recompute_across_representations(self):
        rows, report = s.compute()
        self.assertEqual(rows, s.OUT.read_bytes())
        self.assertEqual(report, s.REPORT.read_bytes())
        data = json.loads(report)
        self.assertFalse(data["physical"])
        self.assertEqual(set(data["models"]), {"binary64", "rational"})
        for proof in data["models"].values():
            self.assertEqual(proof["comparisons"], 64)
            self.assertTrue(
                Q("1.00074") < Q(proof["necessary_u_below_ps"]) < Q("1.00075")
            )
            self.assertLess(Q(proof["supremum_bound_on_lead_ps"]), Q("-1.99851"))
            self.assertLess(Q(proof["uniform_zero_u_bound_on_lead_ps"]), Q("-3.23481"))


if __name__ == "__main__":
    unittest.main()
