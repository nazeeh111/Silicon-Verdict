"""Clock signs, half-picosecond allowance and held-out feature independence."""

import unittest
from fractions import Fraction

from . import derates, fit


class Check(unittest.TestCase):
    def test_arithmetic(self):
        a = (("x", "A", (1, 2)), ("x", "X", (2, 3)), ("launch", "CLK", (4, 5)))
        b = a[:2] + (("capture", "CLK", (6, 7)),)
        spec = {
            "clock_to_q_ps": (8, 9),
            "combinational_ps": (13, 14),
            "wire_ps": (3, 4),
            "period_ps": (276, 285),
            "setup_ps": (5, 6),
            "logic_stages": 2,
        }
        r = derates.envelope(spec, a, b)
        self.assertEqual(r["common_entries"], 2)
        self.assertEqual(r["rounding_allowance_fs"], 525 * 7 + 475 + 500)
        self.assertEqual(
            r["estimates"]["separate"],
            (1050 * 28 + 255000 - 950 * 7, 1050 * 32 + 256000 - 950 * 6),
        )
        self.assertEqual(
            r["estimates"]["scaled"][1] - r["estimates"]["separate"][1],
            1050 * 5 - 950 * 3,
        )
        self.assertEqual(r["estimates"]["raw"], (276000, 285000))
        self.assertEqual(derates.split(a, a), 3)
        self.assertRaises(ValueError, derates.split, a, (b[-1], *a))
        self.assertEqual(
            [derates.miss(n, (2, 4)) for n in range(1, 6)], [-1, 0, 0, 0, 1]
        )

    def test_fit(self):
        desc = fit.run()
        self.assertEqual(len(desc["weights"]), 3)
        r = {
            "estimates": {k: (200000, 300000) for k in derates.METHODS},
            "sdf_clock_removal_fs": 20000,
            "common_entries": 4,
            "rounding_allowance_fs": 10000,
        }
        w = fit.fit([{**r, "period_fs": 278963} for _ in range(96)])
        self.assertEqual(w, [[-21037, 1]] + [[0, 1]] * 5)
        self.assertEqual(fit.prediction(w, r)["adjusted"], 278963)
        for v in desc["weights"].values():
            self.assertEqual(
                fit.prediction(v, r),
                fit.prediction(v, {**r, "period_fs": 10**14, "sta_removal_fs": 999}),
            )
        self.assertEqual(
            fit.solve([[Fraction(2), Fraction(1)], [Fraction(1), Fraction(2)]], [1, 2]),
            [0, 1],
        )
