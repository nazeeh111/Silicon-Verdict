"""Exercise the prospective rules on old inputs and explicit adverse examples."""

import json
import unittest
from copy import deepcopy

import issuance as programs
import policy_cost as score
import runner


class Checks(unittest.TestCase):
    def test_separation(self):
        groups = programs.frames()
        ordered = [*groups["north"], *groups["south"]]
        self.assertEqual(len(set(ordered)), 88)
        self.assertFalse(set(ordered) & set(programs.c.panel()))
        self.assertEqual(len(set(ordered) | set(programs.c.panel())), 120)
        self.assertEqual(set(ordered) | set(programs.c.panel()), set(programs.c.FRAME))

    def test_rerank(self):
        book = json.loads(programs.c.PROGRAMS.read_bytes())
        rows = programs.train(book)
        model = programs.c.fit(rows)
        for item in rows:
            a, b = item["mapped"]
            i, j = item["routed"]
            self.assertAlmostEqual(item["gain"], 100 * (j - i) / j if a < b else 0)
        sample, models = next(iter(book["programs"].items()))
        picks = programs.propose(models, model, book["beta"])
        self.assertEqual(picks["pairs"]["anchor"], ["split", "signed"])
        self.assertEqual(picks["pairs"]["split"], ["signed", "split"])
        costs = dict.fromkeys(programs.c.METHODS, 12000)
        before = {"choices": {sample: {"cost": {"mapped_fs": costs}}}}
        ledger = {"choices": {sample: picks}, "programs": {sample: models}}
        from unittest.mock import patch

        with patch.object(programs, "LOCK", programs.c.PROGRAMS):
            result = runner.decisions(ledger, before)["cases"][sample]
            self.assertEqual(result["split"]["select"], "signed")
            self.assertEqual(result["anchor"]["select"], "split")
            self.assertEqual(result["adaptive"]["select"], "split")
            bad = deepcopy(ledger)
            bad["programs"][sample]["split"]["source"] = models["signed"]["source"]
            with self.assertRaises(ValueError):
                runner.decisions(bad, before)

    def test_no_substitution(self):
        def task(n, a, b, complete):
            def source(p):
                return {"rtl": p, "mapped": p, "period_fs": p}

            return {
                "task": str(n),
                "policies": {"pair_split": source(a), "pair_learned": source(b)},
                "complete": complete,
                "best_available_fs": 100,
            }

        items = [task(1, 100, 110, True), task(2, 120, 100, True)]

        def compare():
            return score.contrast(items, "split", "learned")

        self.assertEqual(compare()["full_delta_pp"], 5)
        self.assertEqual(compare()["complete_tasks"]["leave_one_out"], [-10, 20])
        items.append(task(3, 100, 100, False))
        self.assertIsNone(compare()["full_delta_pp"])
        self.assertEqual(compare()["ties"], 1)
        items.append(task(4, None, 100, False))
        self.assertEqual(compare()["missing"], ["4"])

    def test_batch_harness(self):
        original = runner.control.g.TARGET
        data = {"cohorts": programs.frames()}
        with runner.context(data) as frames:
            self.assertEqual(set(frames), set(programs.SIDES))
            self.assertEqual(runner.act.ITEMS, 396)
            runner.act.validate_compatibility()
            self.assertEqual(runner.act.original.OPT, programs.c.METHODS)
            self.assertEqual(programs.r.FRAME, programs.c.FRAME)
            self.assertEqual(runner.control.g.TARGET, programs.DATA)
        self.assertEqual(runner.control.g.TARGET, original)
        self.assertNotEqual(programs.r.FRAME, programs.c.FRAME)


if __name__ == "__main__":
    unittest.main()
