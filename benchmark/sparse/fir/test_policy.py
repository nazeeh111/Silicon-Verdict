"""Verify calibration and the minimax rule without any new placement data."""

import unittest
from fractions import Fraction as Q

from ..accumulate import learn as L
from . import policy as P


class Calibration(unittest.TestCase):
    def test_normal_equations(self):
        record, models = P.train()
        self.assertEqual(record["sources"], {"fitted": 198, "updated": 388})
        data = L.training()
        origin = set(data)
        for mode in ("fitted", "updated"):
            if mode == "updated":
                data.update(P.additional())
            self.assertEqual(len(data), 32 if mode == "fitted" else 56)
            self.assertEqual(len(origin), 32)
            # Independently calculate centered normal equations using
            # pair differences rather than the implementation's sums.
            from itertools import combinations

            terms = [[Q(0) for _ in range(L.D + L.K)] for _ in range(L.D)]
            for cases in data.values():
                w = Q(1, len(cases) ** 2)
                part = [[0] * (L.D + L.K) for _ in range(L.D)]
                for (x, u), (y, v) in combinations(cases.values(), 2):
                    vector = [s - t for s, t in zip(x, y, strict=True)]
                    diffs = vector + [
                        (s - t) * 1000 - vector[0] for s, t in zip(u, v, strict=True)
                    ]
                    for i, t in enumerate(vector):
                        for j, z in enumerate(diffs):
                            part[i][j] += t * z
                for i, row in enumerate(part):
                    for j, x in enumerate(row):
                        terms[i][j] += x * w
            for i, row in enumerate(terms):
                row[i] += Q(10**18, 256)
                for c in range(6):
                    self.assertEqual(
                        sum(row[j] * models[mode][j][c] for j in range(L.D)),
                        row[L.D + c],
                    )

    def test_interpolation(self):
        a = {"a": 0, "b": 7, "c": 15}
        b = {"a": [31, 6, 19, 25, 31, 8], "b": [14, 4, 14, 2, 8, 15], "c": [0] * 6}
        actual = P.guard(a, b, 2)
        self.assertEqual(actual, {"a": 31, "b": 15, "c": 30})
        for j, val in actual.items():
            outcomes = [
                (12 - r) * 2 * (a[j] - a[k]) + r * (b[j][c] - b[k][c])
                for r in range(13)
                for k in a
                for c in range(6)
            ]
            self.assertEqual(max(outcomes), 12 * val)
        with self.assertRaises(ValueError):
            P.guard(a, {"a": [0] * 6}, 1)

    def test_order(self):
        values = {
            "f0v1-balanced": 21,
            "f0v1-sparse": 21,
            "f0v1-csa": 21,
            "f0v1-direct": 21,
        }
        row = P.pick(values)
        self.assertEqual(row["chosen"], "f0v1-direct")
        self.assertEqual(
            row["ties"], ["f0v1-direct", "f0v1-balanced", "f0v1-csa", "f0v1-sparse"]
        )


if __name__ == "__main__":
    unittest.main()
