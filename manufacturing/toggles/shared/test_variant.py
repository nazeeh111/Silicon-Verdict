"""Quantified transfer tests on coupled circuits and tamper rejection."""

import itertools
import json
import unittest
from fractions import Fraction as Q

from . import refine, resolve, traces, variant, verify
from .variant import Pair

L = {(0, 2): 31, (1, 3): 11, (2, 3): 7, (-1, 2): 3}
W = {(0, 2): 9, (1, 3): 10, (2, 3): 7, (-1, 3): 5}


def reference(weights, drive, keys, changes):
    # The independent full-graph solver accepts rational scaling via integers.
    perturbed = {
        k: weights[k] * (100 + d)
        for k, d in zip(keys, changes, strict=True)
        if k in weights
    }
    return sum(resolve.energy(perturbed, drive, 100).values())


class Controls(unittest.TestCase):
    def test_endpoints_and_vertex(self):
        self.assertEqual(variant.minimum(3, 1, 0, 2), Q(-1, 12))
        self.assertEqual(variant.minimum(-4, 3, 0, 2), -22)
        self.assertEqual(variant.minimum(0, 0, 7, 1), 7)
        self.assertEqual(variant.minimum(1, 9, 7, 1), -1)
        self.assertEqual(variant.minimum(1, 9, 7, 0), 7)
        self.assertRaises(ValueError, variant.minimum, 2, 1, 0, -1)

    def test_coupled_grid_with_two_unmatched_shunts(self):
        pair = Pair.make([2, 3], L, W)
        drive = [1, -1]
        out = pair.compare(drive, 0)
        self.assertGreater(out.nominal.value, 0)
        alternate = pair.transfer(0, out.witness, steps=5)
        ref = pair.span(0, out.witness.zl, out.witness.signs, 5)
        exact = []
        for code in itertools.product((-1, 0, 1), repeat=len(pair.keys)):
            score = reference(L, drive, pair.keys, code) - reference(
                W, drive, pair.keys, code
            )
            point = pair.evaluate(drive, 0, code)
            self.assertEqual(point.value, score)
            for a, b, m in zip(point.zl, out.witness.zl, ref, strict=True):
                self.assertLessEqual(abs(a - b), m)
            exact.append(score)
        self.assertEqual(len(exact), 243)
        self.assertLessEqual(max(out.projection, out.transfer, alternate), min(exact))
        self.assertLessEqual(min(exact), out.witness.value)
        self.assertEqual(pair.compare(drive, 1).nominal.value, -out.nominal.value)
        # A polarity inversion of every drive keeps every quadratic margin.
        self.assertEqual(pair.compare([-1, 1], 0).transfer, out.transfer)

    def test_missing_and_infeasible(self):
        pair = Pair.make([2, 3], L, W)
        self.assertRaises(ValueError, pair.drops, 0, [1, -1], [-1, 0, 1, 1, 2])
        self.assertRaises(ValueError, pair.drops, 0, [1], [-1, 0, 1, 1, 0])
        self.assertRaises(ValueError, pair.drops, 0, [1, -1], [1])
        self.assertRaises(ValueError, Pair.make, [2, 3], L, {(0, 1): 3})
        self.assertRaises(ValueError, Pair.make, [2, 3], L, {(0, 2): -3})
        open_island = Pair.make([2, 3], {(2, 3): 1}, W)
        self.assertRaises(
            ValueError, open_island.drops, 0, [0, 0], [0] * len(open_island.keys)
        )

    def test_integer_certificate_preserves_errors(self):
        pair = Pair.make([2, 3], L, W)
        point = pair.compare([1, -1], 0)
        graph = 2, [2, 3], pair.keys, pair.c
        marks = "".join({-1: "-", 0: "0", 1: "+"}[s] for s in point.witness.signs)
        for iterations in (0, 1, 3, 100):
            nominal, lower, corner = verify.verify_drop(
                [1, -1], graph, 0, marks, iterations
            )
            self.assertLessEqual(nominal[0], point.nominal.value * verify.S**2)
            self.assertGreaterEqual(nominal[1], point.nominal.value * verify.S**2)
            q = point.witness.value * 100 * verify.S**2
            self.assertLessEqual(corner[0], q)
            self.assertGreaterEqual(corner[1], q)
            self.assertLessEqual(lower, q)
            if iterations == 0:
                self.assertLess(lower, 0)
            if iterations == 100:
                self.assertGreater(lower, 0)
        self.assertRaises(
            ValueError, verify.verify_drop, [1, -1], graph, 0, marks[:-1] + "x"
        )

    def test_stimulus_and_commitment(self):
        for k, n in (("mixed", 18), ("swapped", 25)):
            words = traces.subset(k)
            graph, pins, ids = verify.read(k)
            self.assertEqual(ids, words)
            self.assertEqual(len(pins), n)
            self.assertEqual(set(pins), set(map(str, ids)))
            raw = json.loads((traces.HERE / (k + "-refined.json")).read_bytes())
            item = raw["cases"][str(words[0])]
            self.assertEqual(len(item["perturbation"]), len(graph[2]))
            self.assertEqual(raw["units_per_fF"], verify.SCORE)
            self.assertEqual(raw["counts"]["open"], 0)
            self.assertFalse(raw["approved"])

    def test_signed_fixed_and_zero_span(self):
        self.assertEqual(
            refine.signed_fixed({(-1, 0): 3, (0, 1): -2}, [-1, 1], 1),
            {(-1, 0): -3, (0, 1): 8},
        )
        self.assertEqual(refine.intervals(Q(-1, 3)), [-3334, -3333])
        self.assertEqual(variant.lower(9, 1, -5, 0, 0), Q(-1, 20))


if __name__ == "__main__":
    unittest.main()
