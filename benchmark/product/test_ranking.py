"""The data below exist only to test denominators, ties and missing routes."""

import unittest

from . import rank


class Ranking(unittest.TestCase):
    def setUp(self):
        self.forecast = {
            k: {"ticks": i + 1, "mapped_fs": 22 - i, "route_ps": 4000}
            for i, k in enumerate(rank.LABELS)
        }
        self.lock = rank.freeze(self.forecast)
        self.obs = {
            k: {
                side: {v: 500000 + i * 50000 for v in rank.VIEWS} for side in rank.SIDES
            }
            for i, k in enumerate(rank.LABELS)
        }

    def test_population(self):
        out = rank.report(self.lock, self.obs)
        self.assertEqual(
            [out["counts"][x]["n"] for x in ("reference", "stress", "all")],
            [16, 16, 231],
        )
        self.assertEqual(out["counts"]["all"]["stable"], 231)
        self.assertEqual(out["counts"]["all"]["robust"], 210)
        self.assertEqual(
            out["counts"]["all"]["mapped_fs_to_worse_tt"]["counts"]["reversal"], 231
        )
        self.assertEqual(out["counts"]["all"]["route_ps_to_worse_tt"]["strict"], 0)
        self.assertEqual(
            out["choices"]["complete_table"]["mapped_fs"]["regret_pct"], 210
        )
        self.assertTrue(all(p["strict"] for p in self.lock["pairs"]))

    def test_missing_first(self):
        self.obs[rank.LABELS[0]]["left"]["tt"] = None
        out = rank.report(self.lock, self.obs)
        self.assertEqual(out["counts"]["all"]["unresolved"], 21)
        costs = out["choices"]["complete_table"]
        self.assertIsNone(costs["ticks"]["regret_pct"])
        self.assertEqual(costs["ticks"]["lower_bound_pct"], 0)
        self.assertIsNone(costs["mapped_fs"]["regret_pct"])
        self.assertAlmostEqual(costs["mapped_fs"]["lower_bound_pct"], 100 * 20 / 11)

    def test_change(self):
        self.obs[rank.LABELS[0]]["right"]["ff"] = 9999999
        out = rank.report(self.lock, self.obs)
        self.assertEqual(out["counts"]["all"]["stable"], 210)
        self.lock["pairs"][1]["sample"] = "other"
        self.assertRaises(ValueError, rank.report, self.lock, self.obs)

    def test_tie(self):
        self.assertEqual(rank.classify(0, 0), "double_tie")
        self.assertEqual(rank.classify(1, 0), "observed_tie")
        self.assertEqual(rank.classify(None, 0), "missing")
        self.assertEqual(rank.classify(0, 1), "predicted_tie")
        self.assertEqual(rank.classify(-1, -1), "agreement")


if __name__ == "__main__":
    unittest.main()
