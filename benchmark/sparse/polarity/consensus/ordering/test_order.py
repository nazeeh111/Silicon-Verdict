"""Exercise equality endpoints, contradictory orders and coupled timing changes."""

import unittest
from itertools import product

from . import method


class TimingOrder(unittest.TestCase):
    def test_cycles(self):
        self.assertIsNone(method.feasible(2, [(0, 1, 0, False), (1, 0, 0, True)]))
        self.assertIsNone(method.feasible(2, [(0, 1, -5, False), (1, 0, 6, False)]))
        self.assertEqual(method.feasible(2, [(0, 1, 0, False), (1, 0, 0, False)])[0], 0)
        self.assertEqual(
            method.feasible(2, [(0, 1, 6, False), (1, 0, -7, True)])[0], 12
        )

    def test_actual_tie_vs_strict_switch(self):
        edge = {("a", "b"): 1}
        # Faster mapped a is slower on the routed table. Equality removes the hit.
        a = method.table({"a": (1, 9), "b": (5, 6)}, edge, "routed")
        self.assertEqual(a["scores"]["0"]["threshold"], 6)
        # Creating a reversal requires a strict crossing.
        b = method.table({"a": (1, 6), "b": (5, 9)}, edge, "routed")
        self.assertEqual(b["scores"]["1"]["threshold"], 7)
        c = method.table({"a": (1, 3), "b": (5, 7)}, edge, "persistent")
        self.assertEqual(set(c["scores"]), {"0"})

    def test_competing_edges(self):
        # Both adjacent edges cannot cross simultaneously at r=1.
        t = method.table(
            {"a": (1, 2), "b": (2, 3), "c": (3, 4)},
            {("a", "b"): 1, ("b", "c"): 1},
            "routed",
        )
        self.assertEqual(t["scores"]["2"]["threshold"], 5)
        self.assertEqual(t["scores"]["1"]["threshold"], 3)
        z = method.table({"a": (1, 2), "b": (2, 3)}, {("a", "b"): 0}, "routed")
        self.assertEqual(method.fold([t, z]), {0: 0, 1: 3, 2: 5})

    def test_small_orders(self):
        # For n=3 integer periods in one perturbed stage, quarter-fs steps
        # need not represent all strict ties. Use sixteenths at r=1/2.
        for periods in ((1, 1, 1), (2, 0, 1), (2, 2, 3), (1, 3, 1)):
            vals = {i: (i, periods[i]) for i in range(3)}
            weights = {(0, 1): 1, (0, 2): -1, (1, 2): 2}
            result = method.table(vals, weights, "routed")
            possible = set()
            for shift in product(range(-8, 9), repeat=3):
                r = [16 * p + s for p, s in zip(periods, shift, strict=True)]
                possible.add(sum(w for (i, j), w in weights.items() if r[i] > r[j]))
            self.assertEqual(
                possible,
                {int(v) for v, k in result["scores"].items() if k["threshold"] <= 2},
            )

    def test_unknown(self):
        with self.assertRaises(ValueError):
            method.table({"a": (1, 1)}, {}, "mystery")


if __name__ == "__main__":
    unittest.main()
