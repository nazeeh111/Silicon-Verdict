"""Counterexamples, exact grids, relabeling and failed certificate controls."""

import json
import unittest
from copy import deepcopy
from itertools import product
from random import Random

from . import cases, family, permanent
from .check_family import confirm


class PersistentOffsets(unittest.TestCase):
    def test_symmetric_comparisons(self):
        a = [(0, (0, 0, 0))]
        b = [(1, (0, 0, -1))]
        for left, right in ((a, b), (b, a)):
            f = permanent.envelope(left, right, 2)
            want = max(
                permanent.loss(left, z) - permanent.loss(right, z)
                for z in product(range(-2, 3), repeat=3)
            )
            self.assertEqual(permanent.upper(f, left, right, 2)[0], want)

    def test_random_grids(self):
        # Feasible dual potentials with integral weights can be taken integral.
        rng = Random(52231)
        for _ in range(64):
            n = rng.randint(1, 4)
            m = rng.randint(2, 4)
            x = []
            y = []
            for _ in range(n):
                times = [[rng.randint(10, 25) for _ in range(3)] for _ in range(m)]
                for side in (x, y):
                    i = rng.randrange(m)
                    side.append(
                        (
                            i,
                            tuple(
                                max(a - b for a, b in zip(times[i], row, strict=True))
                                for row in times
                            ),
                        )
                    )
            for left, right in ((x, y), (y, x)):
                bound = permanent.envelope(left, right, 2)
                crossing = permanent.crossing(bound)
                for r in (0, 1, 2):
                    value, z = permanent.upper(bound, left, right, r)
                    brute = max(
                        permanent.loss(left, t) - permanent.loss(right, t)
                        for t in product(range(-r, r + 1), repeat=m)
                    )
                    self.assertEqual(brute, value)
                    self.assertEqual(value >= 0, crossing is not None and crossing <= r)
                    self.assertTrue(all(abs(bias) <= r for bias in z))

    def test_pruning_boundary_and_failed_domain(self):
        items = [(0, (0, 4, 5))]
        found = permanent.frontier(items, 2)
        self.assertEqual(len(found), 2)
        lines = permanent.envelope(items, items, 2)
        with self.assertRaisesRegex(ValueError, "screened"):
            permanent.upper(lines, items, items, 3)
        with self.assertRaisesRegex(ValueError, "budget"):
            permanent.frontier(items, -1)
        with self.assertRaisesRegex(ValueError, "budget"):
            permanent.frontier(items, 1.0)
        with self.assertRaisesRegex(ValueError, "malformed"):
            permanent.frontier([(0, (1, 0))], 0)

    def test_shared_offset_example(self):
        items = cases.load()["combined"]["filter"]
        doc = family.exact(items)
        self.assertEqual(doc["bounds_fs"]["10000"], ["-52528", "106289"])
        self.assertEqual(doc["tie_radius_fs"], "32223/8")
        self.assertEqual(confirm(items, doc), 72)
        data = json.loads((cases.ROOT / "permanent.json").read_bytes())
        self.assertEqual(data["cohorts"]["combined"]["filter"], doc)
        for change in ("offset", "root", "interval", "missing", "order"):
            d = deepcopy(doc)
            if change == "offset":
                d["extremal_offsets_fs"]["5000"][0][0] = "5001"
            elif change == "root":
                d["tie_radius_fs"] = "4321"
            elif change == "interval":
                d["bounds_fs"]["25000"][1] = "0"
            elif change == "missing":
                d["changes"].pop()
            else:
                d["methods"].reverse()
            with self.assertRaises(ValueError):
                confirm(items, d)

    def test_tied_different_choices(self):
        t, _, _, maps = cases.load()["initial"]["filter"]["p0v6"]
        a, b = "p0v6-direct", "p0v6-balanced"
        self.assertEqual(t[a], t[b])
        self.assertNotEqual(maps[a], maps[b])
        one = {"p0v6": (t, a, b, maps)}
        exact = family.exact(one)
        self.assertEqual(exact["tie_radius_fs"], "0")
        confirm(one, exact)
        exact["tie_radius_fs"] = "5000"
        exact["tie_offsets_fs"] = ["0"] * 10
        with self.assertRaisesRegex(ValueError, "nominal tie"):
            confirm(one, exact)

    def test_identical_choices_need_no_rows(self):
        self.assertEqual(confirm({}, family.exact({})), 0)


if __name__ == "__main__":
    unittest.main()
