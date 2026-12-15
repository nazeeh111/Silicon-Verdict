"""Keep the timeout distinct from its separately verified follow-up."""

import copy
import csv
import io
import json
import unittest

from . import panel, recovery, timeout


class Recovered(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = (panel.SECOND / "outcomes.csv").read_bytes()
        cls.after = (recovery.HERE / "complete.csv").read_bytes()
        cls.actual = panel.load(recovery.HERE / "repeat.json", recovery.REPEAT)["row"]
        cls.output = json.loads(recovery.RESULT.read_bytes())

    def test_single_verified_change(self):
        recovery.compare_tables(self.before, self.after, self.actual)
        bad = copy.deepcopy(self.actual)
        bad["right"]["views"]["tt"]["period_fs"] += 1
        with self.assertRaisesRegex(ValueError, "unverified side"):
            recovery.compare_tables(self.before, self.after, bad)

    def test_prior_row_is_immutable(self):
        self.assertEqual(panel.hashed(panel.SECOND / "holdout.json"), timeout.OBSERVED)
        old, csv2 = [
            list(csv.DictReader(io.StringIO(b.decode())))
            for b in (self.before, self.after)
        ]
        i = next(i for i, r in enumerate(old) if r["right_failure"])
        self.assertEqual([r["target"] for r in [old[i], csv2[i]]], ["", "2846355"])
        old[0]["left"] = "100"
        stream = io.StringIO()
        w = csv.DictWriter(stream, fieldnames=list(old[0]))
        w.writeheader()
        w.writerows(old)
        with self.assertRaises(ValueError):
            recovery.compare_tables(stream.getvalue().encode(), self.after, self.actual)

    def test_frontier(self):
        result = self.output["post_hoc_equal_budget"]
        self.assertEqual(
            result["rank"][:3], ["pair_analytic", "pair_learned", "pair_skew"]
        )
        self.assertEqual(result["first_possible_tie_ppm"], 9321)
        self.assertTrue(self.output["first_trial_withheld"])
        for k, v in result["by_policy_ppm"].items():
            series = self.output["witnesses"]["pair_analytic_vs_" + k]["probes"]
            by = {item["ppm"]: item for item in series}
            self.assertLess(by[v - 1]["exact_pp"][1][0], 0)
            self.assertGreaterEqual(by[v]["exact_pp"][1][0], 0)
        self.assertEqual(result["challengers"], ["pair_skew"])

    def test_same_exact_endpoints(self):
        ref = panel.load(timeout.ANSWER, recovery.PARTIAL)
        for key, r in ref["every_positive_completion_if_eligible"]["contrasts"].items():
            observed = self.output["witnesses"][key]
            recovery.matched(observed, r)
            changed = copy.deepcopy(observed)
            changed["probes"][1]["exact_pp"][0][0] -= 1
            with self.assertRaisesRegex(ValueError, "incompatible endpoint"):
                recovery.matched(changed, r)


if __name__ == "__main__":
    unittest.main()
