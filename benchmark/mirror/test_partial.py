"""Enumerate bounded completions independently of the optimum-partition argument."""

import unittest
from fractions import Fraction
from itertools import combinations_with_replacement, product

from partial import aggregate, interval


class Incomplete(unittest.TestCase):
    def test_integer_panels(self):
        options = list(combinations_with_replacement((1, 2, 3), 2))
        count = 0
        for frame in product(options, repeat=3):
            costs = dict(zip("abc", frame, strict=True))
            outcomes = list(product(*(range(a, b + 1) for a, b in frame)))
            for x, y in product(range(3), range(4)):
                scores = [
                    Fraction(
                        100 * (values[x] - (min(values) if y == 3 else values[y])),
                        min(values),
                    )
                    for values in outcomes
                ]
                self.assertEqual(
                    interval(costs, "abc"[x], None if y == 3 else "abc"[y]),
                    (min(scores), max(scores)),
                )
                count += 1
        self.assertEqual(count, 2592)

    def test_unbounded(self):
        rows = {"x": (2, None), "y": (3, 3), "z": (1, None)}
        self.assertEqual(interval(rows, "x", "x"), (0, 0))
        self.assertEqual(interval(rows, "x", "z"), (None, None))
        self.assertEqual(interval(rows, "x", "y"), (-100, None))
        self.assertEqual(interval(rows, "y", "x"), (None, 100))
        self.assertEqual(interval(rows, "x"), (0, None))
        self.assertEqual(interval(rows, "y"), (0, 200))
        self.assertEqual(aggregate([(0, 0), (None, 1)]), (None, Fraction(1, 2)))

    def test_no_fake_ceiling(self):
        for frame in (
            {"x": (1, None)},
            {"x": (3, 2)},
            {"x": (0, 1)},
            {"x": (True, 1)},
            {"x": (3, False)},
        ):
            with self.assertRaises(ValueError):
                interval(frame, "x")
        with self.assertRaises(ValueError):
            aggregate([])


if __name__ == "__main__":
    unittest.main()
