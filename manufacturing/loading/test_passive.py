"""Compare energy and charge enclosures with small exact Schur complements."""

import unittest
from fractions import Fraction
from itertools import combinations
from random import Random

from . import passive, rational, recount


def reference(model):
    """Eliminate unknown voltages with independent rational Gaussian elimination."""
    d = model["diagonal"]
    size = len(d)
    matrix = [
        [Fraction(int(i == j) * d[i]) for i in range(size)] + [Fraction(0)]
        for j in range(size)
    ]
    for i, j, w in model["mutual"]:
        matrix[i][j] = matrix[j][i] = -Fraction(w)
    ground, neighbors = model["sources"]["one"]
    for i, w in neighbors:
        matrix[i][-1] = Fraction(w)
    for i in range(size):
        matrix[i] = [t / matrix[i][i] for t in matrix[i]]
        for j in range(size):
            if j != i:
                matrix[j] = [
                    a - b * matrix[j][i]
                    for a, b in zip(matrix[j], matrix[i], strict=True)
                ]
    return ground - sum(w * matrix[i][-1] for i, w in neighbors)


class Reduction(unittest.TestCase):
    def project(self, edges):
        model = passive.project({"one": "x"}, {"x", "z"}, edges)
        report = passive.Passive(model).solve("one")
        self.assertEqual(report, passive.Passive(model).dense("one"))
        return model, report

    def test_series(self):
        model, row = self.project(
            {("f", "x"): 6000000, ("f", "z"): 3000000, ("x", "z"): 500000}
        )
        self.assertEqual(reference(model), 2500000)
        self.assertEqual([row["cut"], row["grounded"]], [500000, 6500000])
        self.assertLessEqual(row["floating"][0], 2500000)
        self.assertGreaterEqual(row["floating"][1], 2500000)

    def test_exact(self):
        gen = Random(373650)
        for n in (1, 2, 4, 8):
            for _ in range(25):
                names = [str(k) for k in range(n)]
                edges = {(x, k): gen.randint(1, 10**10) for k in "xz" for x in names}
                for a, b in combinations(names, 2):
                    if gen.randrange(2):
                        edges[a, b] = gen.randint(0, 10**11)
                model, row = self.project(edges)
                target = reference(model)
                self.assertEqual(rational.reduce_network(model)["one"], target)
                for method in ("floating", "flux"):
                    lo, hi = row[method]
                    self.assertLessEqual(lo, target)
                    self.assertGreaterEqual(hi, target)
                self.assertGreaterEqual(row["grounded"], target)
                self.assertLessEqual(row["cut"], target)

    def test_island(self):
        _, row = self.project(
            {("a", "b"): 120000, ("f", "x"): 400000, ("x", "z"): 79000}
        )
        self.assertEqual(row["active"], 1)
        model, _ = self.project(
            {("a", "b"): 900000, ("f", "x"): 100000, ("x", "z"): 350000}
        )
        self.assertEqual(rational.reduce_network(model)["one"], 350000)
        self.assertEqual(row["floating"], [79000, 79000])
        _, row = self.project({("x", "z"): 10})
        self.assertEqual(row["floating"], [10, 10])

    def test_split_load(self):
        edges = {("a", "b"): 12, ("a", "x"): 17, ("b", "y"): 19, ("x", "y"): 23}
        model = passive.project({"one": "x", "two": "y"}, {"x", "y"}, edges)
        reduced = rational.reduce_network(model)
        expected = 23 + 1 / (Fraction(1, 12) + Fraction(1, 17) + Fraction(1, 19))
        self.assertEqual(reduced, {"one": expected, "two": expected})
        model["diagonal"][0] = 0
        with self.assertRaises(ValueError):
            rational.reduce_network(model)

    def test_admission(self):
        values = {
            "a_lo": 105,
            "a_hi": 108,
            "a_cut": 80,
            "a_grounded": 120,
            "a_flux_lo": 100,
            "a_flux_hi": 115,
        }
        rational.check(values, "a", Fraction(317, 3))
        with self.assertRaisesRegex(ValueError, "enclosure"):
            rational.check(values, "a", 104)
        values["a_flux_hi"] = 101
        with self.assertRaisesRegex(ValueError, "enclosure"):
            rational.check(values, "a", 106)
        self.assertEqual(recount.sign(0, 0), "equal")
        for a, b in [(-1, 0), (0, 1), (-1, 1)]:
            self.assertEqual(recount.sign(a, b), "open")
        with self.assertRaisesRegex(ValueError, "inverted"):
            recount.sign(3, 1)

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            self.project({("x", "z"): -2})
        model, _ = self.project({("f", "x"): 70})
        model["diagonal"][0] = 69
        with self.assertRaises(ValueError):
            passive.Passive(model)
