"""Check sharp regret bounds and optimality over small complete frames."""

import itertools
import unittest
from fractions import Fraction

from budget import check, minimum, visit


class Bounds(unittest.TestCase):
    def test_exhaustive(self):
        labels = "abcd"
        # Ties at the stopping threshold need not be probed.
        for data in itertools.product((1, 2, 3), repeat=8):
            left = dict(zip(labels, data[:4], strict=True))
            right = dict(zip(labels, data[4:], strict=True))
            ordered = sorted(labels, key=left.get)
            truth = minimum(left, right)
            for strategy in (ordered, list(reversed(ordered))):
                calls = {}

                def paid(k, calls=calls, right=right):
                    self.assertNotIn(k, calls)
                    calls[k] = right[k]
                    return calls[k]

                out = visit(left, paid, strategy, 4)
                self.assertEqual(check(left, out, calls), 0)
                self.assertGreaterEqual(len(calls), truth["minimum"])
                self.assertTrue(out["certificate"]["certified"])
                self.assertEqual(out["certificate"]["upper_fs"], truth["best_fs"])
                if len(set(left.values())) == len(left) and strategy == ordered:
                    self.assertEqual(len(calls), truth["minimum"])

    def test_attained(self):
        left = {"a": 10, "b": 20, "c": 24}
        right = {"a": 30, "b": 4, "c": 7}
        first = visit(left, right.__getitem__, list(left), 1)
        self.assertFalse(first["certificate"]["certified"])
        self.assertEqual(check(left, first, {"a": 30}), Fraction(1, 2))
        with self.assertRaises(ValueError):
            check(left, first, right)
        first["certificate"]["upper_fs"] = 10
        with self.assertRaises(ValueError):
            check(left, first, {"a": 30})
        self.assertIsNone(visit(left, self.fail, list(left), 0)["certificate"])
        full = visit(left, right.__getitem__, list(left), 3)
        self.assertEqual(full["completed"], ["a", "b"])
        self.assertTrue(full["certificate"]["certified"])

    def test_ties(self):
        left = {"a": 1, "b": 1, "c": 3}
        right = {"a": 4, "b": 1, "c": 5}
        self.assertEqual(minimum(left, right)["minimum"], 1)
        self.assertEqual(visit(left, right.get, list(left), 3)["completed"], ["a", "b"])
        self.assertEqual(visit(left, right.get, ["b", "c", "a"], 3)["completed"], ["b"])

    def test_lower_can_be_strict(self):
        info = minimum({"a": 1, "b": 2}, {"a": 3, "b": 2})
        self.assertEqual(info["lower_bound"], 1)
        self.assertEqual(info["minimum"], 2)
        for costs in itertools.product(range(1, 6), repeat=4):
            left = {k: k + 1 for k in range(4)}
            right = dict(enumerate(costs))
            result = visit(left, right.get, [0, 1, 2, 3], 4)
            self.assertEqual(len(result["completed"]), minimum(left, right)["minimum"])

    def test_uncertainty(self):
        left = {"a": 100, "b": 50100, "c": 50101}
        for extra in (0, 1):
            right = {"a": 70, "b": 50100 + extra, "c": 60000}
            self.assertEqual(
                minimum(left, right)["strict_minimum"], 2 if extra else None
            )
            # The nominal rule may stop without acquiring the stricter proof.
            self.assertFalse(
                visit(left, right.get, list(left), 3)["certificate"]["robust_unique"]
            )
        left["b"] += 1
        self.assertTrue(
            visit(left, right.get, list(left), 3)["certificate"]["robust_unique"]
        )

    def test_bad_inputs(self):
        first = {"x": 1, "y": 2}
        for sequence, limit in (
            (["x"], 1),
            (["y", "y"], 2),
            (["a", "b"], 0),
            (list(first), 3),
            (list(first), True),
        ):
            with self.assertRaises(ValueError):
                visit(first, first.get, sequence, limit)
        for bad in (-1, 0, None, True, 1.1):
            with self.assertRaises(ValueError):
                visit(first, lambda _, v=bad: v, list(first), 1)


if __name__ == "__main__":
    unittest.main()
