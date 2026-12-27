"""Challenge denominators, union membership, and the scope of each result."""

import json
import unittest
from copy import deepcopy

from . import audit, check, layout, queries, score


class Accounts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pred, cls.screen, cls.layout = layout.read()
        cls.result, cls.files = score.analyze(cls.pred, cls.screen, cls.layout)

    def test_round_trip(self):
        for f, buf in self.files.items():
            self.assertEqual((score.archive.DEST / f).read_bytes(), buf)
        self.assertEqual(self.result["placements"], 220)
        self.assertEqual(self.result["unobserved_placements"], 740)
        self.assertEqual(self.result["primary"], "failed")
        self.assertEqual(self.result["worst_case_queries"], queries.verify())

    def test_two_is_inadequate(self):
        fake = queries.example()
        self.assertEqual(fake["two_losses"], {"A": 1, "B": 2})
        self.assertEqual(fake["three_losses"], {"A": 4, "B": 3, "C": 4})

    def test_denominators(self):
        for n in range(8):
            for u in range(8):
                for d in (-7899, 0, 7899) if n else (0,):
                    self.assertEqual(
                        score.eligible(d, n, u), check.enumerate_counts(d, n, u)
                    )
        self.assertTrue(score.eligible(0, 0, 3)["possible_empty"])
        self.assertIsNone(score.eligible(0, 0, 0)["nonempty_range_fs"])
        self.assertEqual(score.eligible(0, 0, 1)["nonempty_range_fs"], ["0", "0"])
        with self.assertRaisesRegex(ValueError, "unobserved"):
            score.eligible(1, 0, 1)
        with self.assertRaisesRegex(ValueError, "coverage"):
            score.eligible(-1, -2, 2)

    def test_use_the_entire_union(self):
        result = self.result["rules"]["remaining"]
        for key in audit.METHODS:
            self.assertEqual(result[key]["unknown"], 37)
            self.assertEqual(
                result[key]["confirmed"], len(self.result["qualified_menus"])
            )
        self.assertEqual(result["agreement"]["source_switches"], 0)
        self.assertEqual(result["agreement"]["confirmed_sum_fs"], 0)

    def test_unsupported_credits(self):
        answers = json.loads(self.files["sensitivity.json"])
        self.assertNotIn("p0v0", answers)
        forged = deepcopy(self.layout)
        forged["p0v0-direct"] = next(iter(forged.values()))
        with self.assertRaisesRegex(ValueError, "extra source"):
            score.analyze(self.pred, self.screen, forged)
        forged.pop("p0v0-direct")
        forged.pop(next(iter(forged)))
        with self.assertRaisesRegex(ValueError, "missing"):
            score.analyze(self.pred, self.screen, forged)
        altered = deepcopy(self.pred)
        p = altered["cases"]["p0v0"]
        i = next(j for j in p["jobs"] if j != p["votes"]["mapped"]["chosen"])
        p["votes"]["agreement"]["chosen"] = i
        with self.assertRaisesRegex(ValueError, "unobserved"):
            score.analyze(altered, self.screen, self.layout)

    def test_whole_menu_fails_without_replacement(self):
        layouts = deepcopy(self.layout)
        task = self.result["qualified_menus"][0]
        nominees = self.pred["cases"][task]["votes"]
        chosen = {v["chosen"] for v in nominees.values()}
        source = next(j for j in self.pred["cases"][task]["jobs"] if j not in chosen)
        layouts[source]["issues"].append("right-signal")
        summary, files = score.analyze(self.pred, self.screen, layouts)
        for key in audit.METHODS:
            r = summary["rules"]["remaining"][key]
            self.assertIn(task, r["disqualified"])
            self.assertIsNone(r["all_eligible_mean_fs"])
            self.assertEqual(r["confirmed"], len(self.result["qualified_menus"]) - 1)
        self.assertNotIn(task, json.loads(files["sensitivity.json"]))

    def test_unreported_loss_and_changed_denominator(self):
        rows = check.table(score.archive.DEST / "tasks.csv", "task")
        table = check.table(score.archive.DEST / "timing.csv", "job")
        intervals = json.loads(self.files["sensitivity.json"])
        skipped = next(k for k, r in rows.items() if r["state"] == "skipped")
        edited = deepcopy(rows)
        edited[skipped]["agreement_loss_fs"] = "0"
        with self.assertRaisesRegex(ValueError, "invented timing"):
            check.check_cases(
                self.pred, self.screen, self.layout, edited, table, intervals
            )
        result = deepcopy(self.result["rules"]["remaining"]["filter"])
        result["confirmed"] += 1
        with self.assertRaisesRegex(ValueError, "denominator"):
            check.recount(rows, "filter", result)


if __name__ == "__main__":
    unittest.main()
