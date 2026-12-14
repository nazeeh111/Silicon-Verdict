"""Negative controls and independent period differences for the frozen comparison."""

import json
import unittest
from collections import Counter

from manufacturing.comparison import CORNERS

from . import judge as j

FIRST = {"winner": 0, "score": 50001}
SECOND = {"winner": 1, "score": 50000}


class Decisions(unittest.TestCase):
    def condition(self, first=200000, second=260000, control=100000):
        return j.conditional_result(
            [[first, first + 100, second, second + 200]] * 6, [control] * 6
        )

    def test_unresolved(self):
        a, b, c = (
            j.outcome(FIRST, self.condition()),
            j.outcome(SECOND, None),
            j.outcome(SECOND, self.condition()),
        )
        scores = j.count([a, b, c])
        self.assertEqual((scores["strict"], scores["resolved"], scores["n"]), (2, 2, 3))
        self.assertIsNone(b["possible"])
        self.assertEqual(scores["reversal_fraction_strict"], 0.5)
        self.assertEqual(scores["worst_excess_fs"], 60100)
        self.assertEqual(scores["local_pairs"], 24)
        self.assertEqual(scores["joint_passes"], 1)
        self.assertEqual(scores["missed_either_orientation"], 1)
        self.assertEqual(scores["period_excess_fs"], 30025)

    def test_equal(self):
        eq = self.condition(control=150000)
        r = j.outcome(FIRST, eq)
        self.assertFalse(r["clear"] or r["possible"])
        self.assertEqual(r["margin_fs"], 50000)
        self.assertEqual(j.count([r])["false_positives"], 1)
        mixed = self.condition(second=199950)
        self.assertEqual(j.outcome(SECOND, mixed)["status"], "mixed")
        self.assertIsNone(
            j.count([j.outcome(FIRST, mixed)])["reversal_fraction_strict"]
        )
        self.assertEqual(j.outcome(FIRST, mixed)["regret_fs"], [50, 0] * 6)

    def test_oracle(self):
        values = {"one": self.condition(), "two": self.condition(second=400000)}
        y = {k: j.outcome(FIRST, v) for k, v in values.items()}
        self.assertEqual(j.budget(["one"], values, values, y)["loss_fs"], 40000)
        self.assertRaises(ValueError, j.budget, ["one", "one"], values, values, y)
        values["three"] = None
        y["three"] = j.outcome(FIRST, None)
        b = j.budget(["one", "three"], values, values, y)
        self.assertIsNone(b["loss_fs"])
        self.assertEqual(b["passes_bounds"], [1, 2])
        self.assertEqual(b["attainable_bounds"], [2, 2])

    def test_pilot(self):
        from asic.deployment import conditional as source

        pilot = json.loads((source.ROOT / "summary.json").read_bytes())
        classes = {"target": [], "draw": []}
        for k, r in pilot["cases"].items():
            left = r["values_fs"]
            self.assertEqual(len(left), 2 * len(CORNERS))
            y = j.conditional_result(left, r["limits_fs"])
            self.assertEqual(y["winner"], r["winner"])
            z = j.outcome({"winner": r["prediction"], "score": r["sdf_fs"]}, y)
            self.assertEqual(z["margin_fs"], r["margin_fs"])
            self.assertEqual(z["lead_fs"], r["predicted_gap_fs"])
            self.assertEqual(z["clear"], r["clear"])
            classes["target" if k.endswith("target") else "draw"].append(z)
        for key, rows in classes.items():
            observed = j.count(rows)
            prior = pilot["groups"][key]
            self.assertEqual(observed["n"], prior["n"])
            self.assertEqual(observed["strict"], prior["consistent_order"])
            self.assertEqual(observed["actual_passes"], prior["clear"])
            self.assertEqual(observed["joint_passes"], prior["joint"])
            self.assertEqual(
                observed["orders"], dict(Counter(r["status"] for r in rows))
            )

    def test_dimensions(self):
        self.assertRaisesRegex(
            ValueError, "shape", j.conditional_result, [[1, 2, 3, 4]] * 5, [10] * 6
        )
        self.assertRaisesRegex(
            ValueError, "period", j.conditional_result, [[True, 2, 3, 4]] * 6, [10] * 6
        )
