"""Compare sharp bounds to enumeration over all offsets, including interiors."""

import random
import unittest
from itertools import product

from . import sensitivity as S


def exhaustive(t, a, b, identity, part, radius):
    names = sorted(set(identity.values()))
    labels = sorted(set(part))
    group = list(product(names, labels))

    def at(point):
        scores = {}
        for job, row in t.items():
            scores[job] = [
                4 * v + point[group.index((identity[job], part[i]))]
                for i, v in enumerate(row)
            ]

        def loss(which):
            return max(
                time - scores[other][k]
                for other in scores
                for k, time in enumerate(scores[which])
            )

        return loss(a) - loss(b)

    results = [at(v) for v in product(range(-radius, radius + 1), repeat=len(group))]
    return min(results), max(results)


class Sharp(unittest.TestCase):
    def test_small(self):
        rng = random.Random(99111)
        for _ in range(12):
            t = {k: [rng.randrange(8) for _ in range(2)] for k in "xyz"}
            for cast in ("xyz", "xxz", "xyy"):
                assignments = dict(zip(t, cast, strict=True))
                for part in ((0, 0), (0, 1)):
                    profile = S.Bounds(t, "x", "y", assignments, part)
                    radii = (1, 2) if len(set(cast)) * len(set(part)) <= 4 else (1,)
                    for r in radii:
                        actual = tuple(
                            q["value_quarter_fs"] for q in profile.interval(r)
                        )
                        self.assertEqual(
                            actual, exhaustive(t, "x", "y", assignments, part, r)
                        )

    def test_aliases_and_ties(self):
        t = {"x": [5, 1], "y": [3, 4]}
        a = S.Bounds(t, "x", "y", {"x": 0, "y": 0}, (0, 1))
        self.assertIsNone(a.erase)
        self.assertEqual([p["value_quarter_fs"] for p in a.interval(1000)], [-4, -4])
        b = S.Bounds(t, "x", "x", {"x": 0, "y": 1}, (0, 1))
        self.assertEqual(b.erase, 0)
        self.assertEqual([p["value_quarter_fs"] for p in b.interval(1000)], [0, 0])
        c = S.Bounds(t, "x", "y", {"x": 0, "y": 1}, (0, 1))
        self.assertEqual(c.erase, 1)  # A quarter-fs makes the two worst losses equal.
        self.assertEqual(c.interval(1)[1]["value_quarter_fs"], 0)
        self.assertEqual(c.interval(0)[1]["value_quarter_fs"], -4)

    def test_full_shape(self):
        rng = random.Random(159)
        for _ in range(3):
            t = {str(k): [rng.randint(800, 1400) for _ in range(6)] for k in range(5)}
            identity = {k: str(int(k) // 2) for k in t}
            results = S.study(t, "1", "3", identity)
            self.assertEqual(len(results), 8)
        with self.assertRaises(ValueError):
            S.study(t, "0", "9", identity)
        with self.assertRaises(ValueError):
            S.study({"x": [0.5]}, "x", "x", {"x": "same"})
        with self.assertRaises(ValueError):
            S.realized({"x": [3]}, {"x": (0,)}, "x", "x", 1, [0])


if __name__ == "__main__":
    unittest.main()
