"""Known crossing, distant crossing, persistent tie and bounded-error checks."""

import unittest
from fractions import Fraction as Q

from ..accumulate import sensitivity as S
from . import radius as R


class Radius(unittest.TestCase):
    def test_known(self):
        # A single setting subtracts the same reference floor from both losses.
        for gap in (1, 2, 50000, 150301, 19999999):
            data = {"a": [1000000], "b": [1000000 + gap], "d": [3000000]}
            ids = S.groups(data, {k: k for k in data}, (0,))
            profile = S.Upper(data, ids, "a", "b")
            self.assertEqual(Q(R.root([profile])["radius_ps"]), Q(gap, 2000))
            with self.assertRaisesRegex(ValueError, "orient"):
                R.root([S.Upper(data, ids, "b", "a")])

    def test_shared(self):
        data = {"a": [100, 100], "b": [101, 102]}
        ids = S.groups(data, {"a": "x", "b": "x"}, (0, 1))
        self.assertIsNone(R.root([S.Upper(data, ids, "a", "b")]))
        self.assertEqual(R.root([])["radius_ps"], "0")
        self.assertEqual(R.root([S.Upper(data, ids, "a", "a")])["radius_ps"], "0")

    def test_signed_sum(self):
        games = []
        for gap in (1, 2, -2):
            table = {"a": [65000 + gap] * 6, "b": [65000] * 6}
            games.append((table, "a", "b", {"a": "A", "b": "B"}))
        for item in R.first_ties(games).values():
            self.assertEqual(item["sum_fs"], 1)
            self.assertEqual(Q(item["tie"]["quarter_fs"]), Q(2, 3))
        for item in R.first_ties([(t, b, a, d) for t, a, b, d in games]).values():
            self.assertEqual(Q(item["tie"]["radius_ps"]), Q(1, 6000))

    def test_against_previous_continuous_result(self):
        import csv

        from ..accumulate import learn as L
        from ..accumulate import placement as P

        games = []
        with (P.ROOT / "timing.csv").open() as handle:
            data = list(csv.DictReader(handle))
        with (P.ROOT / "tasks.csv").open() as handle:
            for case in csv.DictReader(handle):
                a, b = case["mapped"], case["fitted"]
                rows = {r["job"]: r for r in data if r["task"] == case["task"]}
                games.append(
                    (
                        {j: [int(r[c]) for c in L.COLUMNS] for j, r in rows.items()},
                        a,
                        b,
                        {j: r["map"] for j, r in rows.items()},
                    )
                )
        results = R.first_ties(games)
        for pool in ("source", "mapped"):
            self.assertEqual(
                results[pool + "-free"]["tie"]["radius_ps"], "167409/14000"
            )
            self.assertEqual(
                results[pool + "-shared"]["tie"]["radius_ps"], "210339/14000"
            )


if __name__ == "__main__":
    unittest.main()
