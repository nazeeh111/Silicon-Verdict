"""Synthetic controls for scenario construction and all four query lists."""

import unittest
from copy import deepcopy

from . import decision as d


class Decisions(unittest.TestCase):
    def setUp(self):
        self.row = {j: [0] * 6 for j in d.METHODS}
        self.maps = {j: j for j in d.METHODS}

    def test_different_order_of_operations(self):
        a, b = (deepcopy(self.row) for _ in range(2))
        a["direct"] = [7, -9] * 3
        b["direct"] = [-9, 7] * 3
        costs, votes = d.evaluate([a, b], tail=1)
        self.assertEqual(costs["average"]["direct"], 0)
        self.assertEqual(costs["scenarios"]["direct"], 14)
        self.assertEqual(costs["scenarios"]["balanced"], 18)
        self.assertEqual(votes["average"]["chosen"], "direct")
        # Alter the active side on the second table. Averaging first masks risk.
        b["direct"] = [-11, 12] * 3
        a["direct"] = [10, -13] * 3
        c = deepcopy(self.row)
        c["direct"] = [4, -1] * 3
        costs, votes = d.evaluate([a, b, c], tail=1)
        self.assertEqual(votes["tail"]["chosen"], "direct")
        self.assertEqual(votes["scenarios"]["chosen"], "balanced")
        self.assertEqual(costs["scenarios"]["direct"], 26)
        self.assertEqual(costs["scenarios"]["balanced"], 25)
        self.assertEqual(votes["scenarios"]["ties"], list(d.METHODS[1:]))

    def test_average_hides_separate_slow_corners(self):
        cases = [deepcopy(self.row) for _ in range(3)]
        for i, case in enumerate(cases):
            case["direct"] = [-6] * 6
            case["direct"][i] = 10
        costs, votes = d.evaluate(cases, tail=1)
        self.assertEqual(votes["average"]["chosen"], "direct")
        self.assertEqual(votes["scenarios"]["chosen"], "balanced")
        self.assertEqual(costs["scenarios"]["direct"], 30)
        self.assertEqual(costs["scenarios"]["balanced"], 18)

    def test_alias_must_share_both_terms(self):
        a = deepcopy(self.row)
        a["direct"][2] = 27
        a["balanced"][2] = 3
        e = deepcopy(self.row)
        e["direct"][2] = -4
        e["balanced"][2] = 39
        self.maps["balanced"] = self.maps["direct"]
        (result,) = d.transfer(a, [e], self.maps)
        self.assertEqual(result["balanced"], result["direct"])
        self.assertEqual(result["balanced"][2], 23)

    def test_missing_or_fractional(self):
        self.row["direct"][4] = 0.5
        with self.assertRaisesRegex(ValueError, "integral"):
            d.evaluate([self.row], 1)
        self.row.pop("direct")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            d.adjusted(self.row, self.row)

    def test_pair_rule(self):
        mapped = {j: k for k, j in enumerate(d.METHODS)}
        mapped["direct"] = mapped["balanced"]
        ticks = {j: 10 for j in d.METHODS}
        c = deepcopy(self.row)
        c["direct"][1] = 25
        c["balanced"][0] = 4
        c["balanced"][3] = 90
        rows = d.trials("p0v0", mapped, ticks, [c])
        self.assertEqual(len(rows), 45)
        self.assertEqual(rows[0]["margin_fs"], 0)
        for k in d.ORDERS:
            self.assertEqual(rows[0][k], 0)
            self.assertEqual(sorted(r[k] for r in rows if r[k]), [1, 2, 3])
        self.assertFalse(any(r["opposed"] for r in rows))
        self.assertEqual(rows[1]["predicted_reversals"], 1)


if __name__ == "__main__":
    unittest.main()
