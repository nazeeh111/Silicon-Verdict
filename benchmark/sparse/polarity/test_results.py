"""Fault controls for the score ledger and common-table uncertainty intervals."""

import csv
import io
import unittest
from copy import deepcopy
from itertools import product

from ..accumulate.learn import loss
from ..program import canonical
from . import placements, route, score
from .verify_results import score_bound


class Results(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.screen, cls.tasks = route.inputs()
        cls.routed = placements.read(cls.screen)

    def test_qualifies_only_after_a_full_table(self):
        row = deepcopy(self.routed)
        choose = self.tasks["p0v6"]["votes"]["mapped"]["chosen"]
        row[choose]["issues"].append("right-signal")
        summary, files = score.analyze(self.screen, self.tasks, row)
        self.assertEqual(summary["primary"], "incomplete")
        self.assertEqual(summary["excluded"], ["p0v6"])
        self.assertEqual(summary["disqualified"]["mapped"], 1)
        self.assertEqual(summary["pairs"]["all"]["task_excluded"], 45)
        self.assertNotIn(b'"p0v6":', files["sensitivity.json"])

    def test_no_substitution(self):
        bad = dict(self.routed)
        bad.pop(next(iter(bad)))
        with self.assertRaisesRegex(ValueError, "placements missing"):
            score.analyze(self.screen, self.tasks, bad)
        changed = deepcopy(self.tasks)
        changed["p0v3"]["votes"]["parent"]["chosen"] = "p7v5-weave"
        with self.assertRaisesRegex(ValueError, "unregistered"):
            score.analyze(self.screen, changed, self.routed)

    def test_subject_and_timing_pins(self):
        part = placements.E.load("a")
        first = next(iter(part["results"].values()))
        first["sides"]["left"]["views"]["tt"]["setup"][0][0] += 10
        with self.assertRaisesRegex(ValueError, "projection"):
            placements.check("a", part, self.screen)
        other = placements.E.load("a")
        other["tools"]["freeze"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "identity"):
            placements.check("a", other, self.screen)

    def test_reproduce_each_file(self):
        summary, files = score.analyze(self.screen, self.tasks, self.routed)
        self.assertEqual(summary["complete"], 16)
        self.assertEqual(summary["primary"], "failed")
        for path, data in files.items():
            self.assertEqual((score.E.RECORDS / path).read_bytes(), data)
        self.assertEqual(files["summary.json"], canonical(summary))

    def test_each_task_difference_and_controls(self):
        with (score.E.RECORDS / "tasks.csv").open(newline="") as f:
            for row in csv.DictReader(f):
                self.assertEqual(row["agreement_reduction_fs"], "0")
                for rule in score.policy.RULES:
                    self.assertEqual(
                        int(row[rule + "_reduction_fs"]),
                        int(row["mapped_fs"]) - int(row[rule + "_fs"]),
                    )
        changed = deepcopy(self.routed)
        chosen = self.tasks["p0v6"]["votes"]["mapped"]["chosen"]
        changed[chosen]["issues"].append("right-signal")
        result, files = score.analyze(self.screen, self.tasks, changed)
        rows = csv.DictReader(io.StringIO(files["tasks.csv"].decode()))
        failed = next(r for r in rows if r["task"] == "p0v6")
        self.assertEqual(result["primary"], "incomplete")
        self.assertTrue(
            all(failed[rule + "_reduction_fs"] == "" for rule in score.policy.RULES)
        )

    def test_pair_interval_on_enumerable_table(self):
        table = {"a": [20000] * 6, "b": [15000, 26000] * 3}
        cert = score.lifetime(table, "a", "b")
        score_bound(table, "a", "b", cert)
        seen = []
        for signs in product((-5000, 5000), repeat=12):
            changed = {
                j: [
                    v + shift
                    for v, shift in zip(table[j], signs[i : i + 6], strict=True)
                ]
                for i, j in [(0, "a"), (6, "b")]
            }
            costs = loss(changed)
            seen.append(4 * (costs["a"] - costs["b"]))
        self.assertEqual(cert["endpoints"]["5"], [min(seen), max(seen)])
        cert["endpoints"]["5"][1] -= 1
        with self.assertRaises(ValueError):
            score_bound(table, "a", "b", cert)

    def test_identity_cancels_without_a_layout_claim(self):
        c = score.lifetime({"a": [100] * 6}, "a", "a")
        self.assertTrue(c["same_choice"])
        self.assertEqual(set(map(tuple, c["endpoints"].values())), {(0, 0)})


if __name__ == "__main__":
    unittest.main()
