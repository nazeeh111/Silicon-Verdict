"""Exact controls for the follow-up protecting the least-covered configuration."""

from copy import deepcopy
from fractions import Fraction
import json
import unittest

from . import balance, protect, study, verify


class Floor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = protect.read()
        cls.table = study.table("both")

    def test_fair_panel(self):
        protect.verify(self.data)
        rules = self.data["rules"]
        self.assertEqual([rules[k]["least_positive_budget"] for k in ("1", "2")], [3, 6])
        shared = rules["1"]["budgets"]["4"]
        equal = rules["2"]["budgets"]["4"]
        safer = rules["2"]["budgets"]["6"]["balanced"]
        self.assertEqual(int(shared["mean"]["minimum"]), 0)
        self.assertEqual(Fraction(int(shared["balanced"]["minimum"]), 2**65), Fraction(33, 256))
        cost = int(shared["mean"]["mass"]) - int(shared["balanced"]["mass"])
        self.assertEqual(Fraction(cost, 6 * 2**65), Fraction(1, 192))
        self.assertEqual(equal["mean"], equal["balanced"])
        self.assertEqual(int(equal["balanced"]["minimum"]), 0)
        self.assertEqual(int(safer["minimum"]), 2**62)

    def test_cost_at_minimum_budget(self):
        rules = self.data["rules"]
        three = rules["1"]["budgets"]["3"]
        six = rules["2"]["budgets"]["6"]

        def mean(entry):
            return Fraction(int(entry["mass"]), 6 * 2**65)

        self.assertEqual(mean(three["mean"]), Fraction(954379, 6291456))
        self.assertEqual(mean(three["mean"]) - mean(three["balanced"]), Fraction(1, 192))
        self.assertEqual(int(three["balanced"]["minimum"]), 2**62)
        self.assertEqual(six["mean"], six["balanced"])
        self.assertEqual(mean(six["mean"]), Fraction(37035, 262144))

    def test_new_exposure_does_not_imply_retention(self):
        prior = json.loads(study.original.trusted(*study.FIXED["prior"]))
        reference = {i for i, row in enumerate(prior["rows"]) if row["arm"] == "reference"}
        results = json.loads(study.RECORD.read_bytes())["prior_schedules"]
        for name, losses in (("same_cases", 27), ("shared", 28), ("closed", 27)):
            row = results[name]
            self.assertEqual(len(reference.intersection(row["old_indices"])), losses)
            self.assertFalse(reference.intersection(row["retained"]))
            self.assertEqual(set(row["losses"]), reference.intersection(row["old_indices"]))
            self.assertEqual(set(row["gains"]), reference.intersection(row["new_indices"]))
        for key, size in (("losses", 6), ("gains", 29)):
            unique = {tuple(prior["rows"][i]["inputs"]) for i in results["closed"][key]}
            self.assertEqual(len(unique), size)

    def test_too_few_settings_or_no_window(self):
        left, right = balance.bands(self.table, 55, 2)[0]
        self.assertEqual((len(left), len(right)), (4, 5))
        # Each assignment needs two hits. No fast hit can serve both.
        self.assertTrue(all(b < c or d < a for a, b, _ in left for c, d, _ in right))
        self.assertEqual(balance.sufficient(self.table, 2, 55), ([None, 2, 2], None))
        eight = [30235, 30346, 32446, 32557, 44625, 44736, 69420, 69531]
        direct = protect.coverage(list(verify.population(verify.inputs()["both"])), eight, 2, 55)
        by_class = study.rate(self.table, [], eight, 55, 2)
        self.assertEqual(direct["by_configuration"], by_class["by_configuration"])
        self.assertEqual(Fraction(int(direct["minimum"]), 2**65), Fraction(1, 2**24))
        # In contrast, no number of settings can help this missing assignment.
        self.assertEqual(balance.bands(self.table, 140, 1)[0][1], [])

    def test_positive_frontier(self):
        for demand, g in ((1, 139), (2, 54)):
            for radius in (1, g - 1, g, g + 1, 650):
                sizes, levels = balance.sufficient(self.table, demand, radius)
                with self.subTest(demand=demand, radius=radius):
                    self.assertEqual(levels is not None, radius <= g)
                    if levels is not None:
                        for earlier, later in zip(levels, levels[1:]):
                            self.assertGreater(later - earlier, 2 * radius)
                        counts = study.rate(self.table, [], levels, radius, demand)
                        self.assertGreater(int(counts["minimum"]), 0)

    def test_reject_changed_decisions(self):
        for error in ("loss", "spacing", "boundary", "test_status", "witness"):
            wrong = deepcopy(self.data)
            runs = wrong["rules"]["1"]
            if error == "loss":
                runs["budgets"]["4"]["balanced"]["mass"] = "0"
            elif error == "spacing":
                runs["budgets"]["3"]["balanced"]["levels_ps"][0] += 1
            elif error == "boundary":
                runs["tolerance"]["largest_ps"] -= 1
            elif error == "witness":
                runs["tolerance"]["levels_ps"] = [30000, 31000, 32000, 33000]
            else:
                wrong["device_tested"] = True
            with self.subTest(error=error), self.assertRaises(ValueError):
                protect.verify(wrong)

    def test_unions_and_intersections(self):
        x = ([[5, 12, 1]], [[11, 18, 1]])
        self.assertEqual(balance.opportunity(x, 3, 1), [11])
        self.assertIsNone(balance.opportunity(x, 3, 2))
        self.assertEqual(balance.opportunity(x, 1, 2), [11, 12])
        y = ([[5, 5, 1]], [[9, 9, 1]])
        self.assertEqual(balance.opportunity(y, 4, 1), [5, 9])
        self.assertIsNone(balance.opportunity(y, 5, 1))
