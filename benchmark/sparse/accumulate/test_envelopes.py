"""Test the continuous bounds and first zero without using the curve constructor."""

import json
import unittest
import zlib
from fractions import Fraction
from itertools import product

from . import envelopes as E
from . import test_score as independent


class Curves(unittest.TestCase):
    def test_continuous(self):
        panel = independent.Prospective
        panel.setUpClass()
        doc = json.loads(zlib.decompress(E.FILE.read_bytes()))
        for key, group in doc["paths"].items():
            unit, model = key.split("-")
            low = []
            for t, bounds in group.items():
                table = panel.tables[t]
                keys = {
                    (j, i): (
                        j if unit == "source" else panel.forecast["screen"][j]["map"],
                        k,
                    )
                    for j in table
                    for i, k in enumerate(independent.GROUPS[model])
                }
                a, b = panel.tasks[t]["mapped"], panel.tasks[t]["fitted"]
                for name, l, r, sign in (("low", b, a, -1), ("high", a, b, 1)):
                    endpoint = independent.constraint_rows(table, keys, l, r)
                    if sign < 0:
                        low.append(endpoint)
                    cursor = 0
                    for segment in bounds[name]:
                        self.assertEqual(cursor, segment["start"])
                        cursor = segment["stop"]
                        # Check every segment at both knots and strictly inside.
                        for x in (
                            segment["start"],
                            cursor,
                            Fraction(segment["start"] + cursor, 2),
                        ):
                            self.assertEqual(
                                sign * endpoint(x),
                                segment["base"] + segment["slope"] * x,
                            )
                    self.assertEqual(cursor, 200000)
            radius = 4000 * Fraction(doc["first_mean_zero"][key]["radius_ps"])
            self.assertEqual(sum(fn(radius) for fn in low), 0)
            self.assertLess(sum(fn(radius - Fraction(1, 1000)) for fn in low), 0)

    def test_sum_and_no_crossing(self):
        def row(i, m):
            return [{"base": i, "slope": m, "start": 0, "stop": E.LAST}]

        self.assertIsNone(E.crossing([row(4, 0)]))
        self.assertEqual(E.crossing([row(4, -2), row(4, -4)])["radius_ps"], "1/3000")

    def test_symmetries(self):
        for a, b in product(("a", "b"), repeat=2):
            t = {"a": [4, 10, 40], "b": [3, 20, 35], "c": [0, 0, 0]}
            prof = E.S.Bounds(t, a, b, {k: k for k in t}, (0, 0, 1))
            for p, m in ((prof.upper, 1), (prof.reverse, -1)):
                path = E.trace(p, m)
                for x in range(90):
                    self.assertEqual(
                        E.at(E.piece(path, x), x), m * p.endpoint(x)["value_quarter_fs"]
                    )
