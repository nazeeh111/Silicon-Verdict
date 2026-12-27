"""Exact grids, asymmetric boxes and examples with mixed signs at one node."""

import unittest
from copy import deepcopy
from fractions import Fraction as Q
from itertools import product
from random import Random

from ...fir.certificate import Certificate
from .check import verify
from .model import centered, independent, interval, upper


def brute(t, g, x, y, grid):
    out = set()
    for errors in product(*grid.values()):
        assignment = dict(zip(grid, errors, strict=True))
        periods = {
            k: [v + assignment[i] for v, i in zip(row, g[k], strict=True)]
            for k, row in t.items()
        }

        def regret(a, periods=periods):
            return max(
                va - vw
                for w in t
                for va, vw in zip(periods[a], periods[w], strict=True)
            )

        out.add(regret(x) - regret(y))
    return min(out), max(out)


class Extremes(unittest.TestCase):
    def validated(self, t, g, a, b, box):
        out = upper(t, g, a, b, box)
        self.assertEqual(out["value"], verify(t, g, a, b, box, out))
        slow = upper(t, g, a, b, box, force_paths=True)
        self.assertEqual(verify(t, g, a, b, box, slow), out["value"])
        return out

    def test_crossed_clock(self):
        t = {"a": [12, 12], "b": [3, 3], "k": [2, 2]}
        g = {"a": [1, 2], "b": [2, 1], "k": [1, 2]}
        box = centered(g, Q(1, 4))
        high = self.validated(t, g, "a", "b", box)
        self.assertFalse(high["single"])
        self.assertEqual(interval(t, g, "a", "b", box), (Q(17, 2), 9))
        self.assertEqual(high["offsets"][1], high["offsets"][2])

    def test_not_every_extremum_is_at_a_vertex(self):
        # With common reference k, R_a=10 and R_b=max(1+x,2-x).
        # Thus the largest difference needs x=1/2 inside the box.
        t = {"a": [12, 12], "b": [3, 4], "k": [2, 2]}
        g = {"a": ["f", "x"], "b": ["x", "f"], "k": ["f", "x"]}
        box = {"f": (0, 0), "x": (0, 1)}
        result = self.validated(t, g, "a", "b", box)
        self.assertEqual(result["value"], Q(17, 2))
        self.assertEqual(result["offsets"]["x"], Q(1, 2))
        self.assertEqual(brute(t, g, "a", "b", box), (8, 8))

    def test_arbitrary_sharing(self):
        # Every walk or cycle on three nodes has a simple representative
        # with length at most three. Integral data therefore admit an
        # optimum on the grid of sixths through longest-path propagation.
        rng = Random(20114)
        grid = {
            0: [0],
            1: [Q(i, 6) for i in range(-6, 7)],
            2: [Q(i, 6) for i in range(7)],
        }
        box = {k: (min(u), max(u)) for k, u in grid.items()}
        for _ in range(70):
            values = {k: [rng.randint(1, 8) for _ in range(4)] for k in "abcd"}
            ids = {k: [rng.randrange(3) for _ in range(4)] for k in values}
            ids["d"][:3] = [0, 1, 2]
            high = self.validated(values, ids, "a", "b", box)
            low = self.validated(values, ids, "b", "a", box)
            self.assertEqual(
                (-low["value"], high["value"]), brute(values, ids, "a", "b", grid)
            )

    def test_product_labels(self):
        rng = Random(8297)
        for _ in range(18):
            vals = {k: [rng.randint(10, 100) for _ in range(4)] for k in "abcde"}
            names = {k: rng.randrange(4) for k in vals}
            columns = [rng.randrange(3) for _ in range(4)]
            groups = {k: [(s, r) for r in columns] for k, s in names.items()}
            cert = Certificate(vals, "a", "b", names, columns)
            for radius in (0, Q(7, 3), 23):
                a = self.validated(vals, groups, "a", "b", centered(groups, radius))
                self.assertTrue(a["single"])
                self.assertEqual(4 * a["value"], cert.upper(4 * radius))

    def test_corrupted_certificates(self):
        t = {"a": [20, 40], "b": [31, 28], "k": [10, 28]}
        g = independent(t)
        box = centered(g, 8)
        original = self.validated(t, g, "a", "b", box)
        self.assertTrue(original["single"])
        for fault in ("offset", "lost", "unknown", "sign"):
            d = deepcopy(original)
            if fault == "offset":
                d["offsets"][("a", 0)] = 9
            elif fault == "lost":
                d["walks"].popitem()
            elif fault == "unknown":
                d["walks"][next(iter(d["walks"]))] = ("zzz", "yy")
            else:
                d["value"] += 1
            with self.assertRaises(ValueError):
                verify(t, g, "a", "b", box, d)

    def test_missing_evidence(self):
        t = {"j": [10, 11]}
        g = independent(t)
        box = centered(g, 10)
        self.assertEqual(interval(t, g, "j", "j", box), (0, 0))
        for bad in [
            {},
            {("j", 0): (-1, 1)},
            {**box, ("j", 0): (3, -1)},
            {**box, ("j", 0): (1.0, 2)},
        ]:
            with self.assertRaises(ValueError):
                upper(t, g, "j", "j", bad)
        with self.assertRaises(ValueError):
            upper({"j": [10.5, 11]}, g, "j", "j", box)


if __name__ == "__main__":
    unittest.main()
