"""Independent checks via pairwise differences and the fitted normal equations."""

import unittest
from fractions import Fraction as Q
from itertools import combinations

from . import learn as L


class Model(unittest.TestCase):
    def test_features(self):
        r = {
            "ideal": {
                "setup": [[20000000 - (i + 10) * 100000, "X"] for i in range(10)],
                "period_fs": 1900000,
                "hold_fs": -340,
                "hold": [[-340, "X"]] * 10,
            },
            "area_um2": "2345.007200",
            "logic": {"gates": 165, "depth": 16, "ticks": 13},
        }
        x = L.inputs(r)
        self.assertEqual(
            x,
            (
                1900000000,
                1450000000,
                900000000,
                -340000,
                2345007200,
                1650000000,
                1600000000,
                1300000000,
            ),
        )
        r["ideal"]["period_fs"] += 1
        with self.assertRaises(ValueError):
            L.inputs(r)

    def test_six_contexts(self):
        # The mean-period winner changes the choice and can have larger worst loss.
        rows = {
            "left": [50, 50, 50, 50, 50, 160],
            "middle": [80] * 6,
            "right": [180, 40, 40, 40, 40, 40],
        }
        self.assertEqual(
            {k: sum(v) for k, v in rows.items()},
            {"left": 410, "middle": 480, "right": 380},
        )
        self.assertEqual(min(rows, key=lambda k: sum(rows[k])), "right")
        self.assertEqual(L.pick(L.loss(rows))["chosen"], "middle")
        self.assertEqual(L.loss(rows), {"left": 120, "middle": 40, "right": 130})
        with self.assertRaises(ValueError):
            L.loss({"bad": [0, 1]})
        self.assertEqual(
            L.pick({"a0m1-contract": 9, "a0m1-majority": 9, "a0m1-direct": 9})[
                "chosen"
            ],
            "a0m1-direct",
        )

    def test_stationarity(self):
        # Use pairwise differences instead of mean-centered moments.
        examples = L.training()
        self.assertEqual(sum(map(len, examples.values())), 198)
        terms = [L.moment(v) for v in examples.values()]
        beta = L.fit(terms, L.FIXED)
        gradient = [[Q(L.FIXED) * x for x in row] for row in beta]
        for group in examples.values():
            n = len(group)
            for (x, a), (y, b) in combinations(group.values(), 2):
                z = [Q(xi - yi, L.SCALE) for xi, yi in zip(x, y, strict=True)]
                for j in range(6):
                    residual = (
                        Q(a[j] - b[j], 10**6)
                        - z[0]
                        - sum(z[i] * beta[i][j] for i in range(8))
                    )
                    for i in range(8):
                        gradient[i][j] -= z[i] * residual / (n * n)
        self.assertEqual(gradient, [[0] * 6 for _ in range(8)])
        for records in examples.values():
            xs = {k: x for k, (x, _) in records.items()}
            ballot, delta, den = L.predict(xs, beta)
            expected = {
                k: [
                    Q(x[0], 1000)
                    + sum(Q(v, 1000) * beta[i][j] for i, v in enumerate(x))
                    for j in range(6)
                ]
                for k, x in xs.items()
            }
            (direct,) = [v for k, v in expected.items() if k.endswith("-direct")]
            for k, d in delta.items():
                self.assertEqual(
                    [Q(v, den) for v in d],
                    [a - b for a, b in zip(expected[k], direct, strict=True)],
                )
            self.assertEqual(ballot, L.pick(L.loss(expected)))

    def test_limit(self):
        examples = L.training()
        beta = L.fit([L.moment(v) for v in examples.values()], "infinity")
        for k, g in examples.items():
            vote, _, _ = L.predict({i: r for i, (r, _) in g.items()}, beta)
            self.assertEqual(vote, L.pick({i: r[0] for i, (r, _) in g.items()}), k)


if __name__ == "__main__":
    unittest.main()
