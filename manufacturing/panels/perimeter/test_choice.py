"""Capped nonnegative weights, ties, exact signs and omission controls."""

import itertools
import json
import unittest
from fractions import Fraction as Q

from . import certificate as cert
from . import choice


class Importance(unittest.TestCase):
    def test_brute_weights(self):
        grid = 12
        vectors = [
            p for p in itertools.product(range(grid + 1), repeat=4) if sum(p) == grid
        ]
        for values in (
            (-11, 2, 1, 1),
            (-2, -2, -1, 5),
            (-2, 2, -2, 2),
            (-3, -2, -4, -5),
        ):
            data = dict(enumerate(map(Q, values)))
            for k, a, b, _ in choice.frontier(data):
                pools = [
                    sum(x * y for x, y in zip(values, w, strict=True))
                    for w in vectors
                    if k * max(w) <= grid
                ]
                self.assertEqual(
                    (a, b), (Q(max(0, -min(pools)), grid), Q(max(0, max(pools)), grid))
                )

    def test_interior(self):
        v = list(map(Q, (-11, 2, 1, 1)))
        gap, where = cert.guarantee(v)
        self.assertEqual((gap, where), (Q(5, 3), [3]))
        # Every vertex at a non-reciprocal cap has a saturated group and a leftover.
        for cap in (Q(3, 10), Q(2, 5), Q(4, 5)):
            n = int(1 / cap)
            weights = [cap] * n + [1 - n * cap] + [Q(0)] * (3 - n)
            dot = [
                sum(a * b for a, b in zip(v, w, strict=True))
                for w in itertools.permutations(weights)
            ]
            self.assertGreaterEqual(max(0, -min(dot)) - max(0, max(dot)), gap)

    def test_crossover_and_tie(self):
        # Both endpoint preferences alone do not decide the interior.
        a = tuple(map(Q, (-10, -1, -1, -1, -1, 6, 7)))
        self.assertLess(sum(a), 0)
        self.assertGreater(-min(a), max(a))
        with self.assertRaisesRegex(ValueError, "at 1/2"):
            cert.guarantee(a)
        for v in ((-1, 1), (0, 0), (1, 2), (-3, 2, 2)):
            with self.assertRaises(ValueError):
                cert.guarantee(map(Q, v))
        with self.assertRaises(ValueError):
            cert.guarantee([-0.5, 0.2])

    def test_omission_and_data(self):
        s = dict(zip("abc", map(Q, (-9, 4, -1)), strict=True))
        self.assertEqual(
            cert.named_losses(s)["exceptions_when_omitted_at_cap_one"], [["a", "210"]]
        )
        doc = cert.compute()
        self.assertEqual(doc, json.loads(cert.RESULT.read_bytes()))
        self.assertFalse(doc["physical"] or doc["approved"])
        self.assertEqual(doc["groups"]["all"]["n"], 366)


if __name__ == "__main__":
    unittest.main()
