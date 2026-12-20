"""Exercise the actual reports and deliberately inconsistent observations."""

import copy
import unittest

from . import assay, independent, score
from .stage import CHECKS, SIGNATURE


class Results(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = score.reports("paths")
        cls.timing, _ = assay.receipt("span")
        cls.doc = assay.document("span", "carryspan")

    def test_choices(self):
        a = score.run()
        independent_report = independent.check()
        for study, cases in independent_report.items():
            observed = a["groups"][study]
            for name, value in cases["counts"].items():
                self.assertEqual(observed["counts"][name], value)
        self.assertEqual(independent_report["span"]["min_step"], 497600)
        self.assertEqual(independent_report["span"]["min_gap"], 2543252)
        self.assertTrue(a["groups"]["span"]["tests"]["brackets"])
        self.assertFalse(a["groups"]["span"]["tests"]["all_top_inputs"])
        self.assertEqual(a["groups"]["span"]["counts"]["rule_all"], 42)
        self.assertEqual(a["groups"]["span"]["counts"]["paired_all"], 42)
        self.assertEqual(a["groups"]["space"]["counts"]["rule_all"], 96)
        self.assertEqual(a["groups"]["space"]["counts"]["paired_all"], 72)
        self.assertEqual(a["groups"]["space"]["counts"]["one_common_paired"], 0)
        self.assertEqual(CHECKS, 24480)

    def test_wrong_report(self):
        for field, value in [
            ("end", 1),
            ("xor", "ffffffff"),
            ("paired_all_A", True),
            ("bit", 30),
            ("lane", 1),
            ("arithmetic_fs", 0),
        ]:
            sample = copy.deepcopy(
                self.entries["carryspan-tt-paths.json"]["signs"]["rise"]
            )
            item = sample["rows"][95]
            self.assertNotEqual(item[field], value)
            item[field] = value
            with self.assertRaises(ValueError):
                score.audit_rows(
                    sample, self.timing["carryspan-tt.rpt"], self.doc, "rise"
                )

    def test_uncertain_side_input(self):
        sample = copy.deepcopy(self.entries["carryspan-tt-paths.json"]["signs"]["fall"])
        v = sample["rows"][95]
        self.assertEqual(int(v["arithmetic_directions"]), 2**32)
        self.assertEqual(score.count(v["arithmetic"]), 0)
        self.assertEqual(score.count(v["bypass"]), 2**64)
        self.assertEqual(score.count(v["paired"]), 0)
        # Even a plausible looking subset with the wrong intersection is invalid.
        v["paired"] = sample["rows"][31]["paired"]
        with self.assertRaises(ValueError):
            score.audit_rows(sample, self.timing["carryspan-tt.rpt"], self.doc, "fall")

    def test_reject_claims(self):
        records = score.reports("logic")
        for field, value in [
            ("physical", True),
            ("approved", True),
            ("gate_sha256", "0" * 64),
        ]:
            candidate = copy.deepcopy(records)
            candidate["carryspan-logic.json"][field] = value
            with self.assertRaises(ValueError):
                score.check_logic(candidate)
        candidate = copy.deepcopy(records)
        self.assertEqual(
            candidate["carryspan-logic.json"]["tests"][0]["result"], SIGNATURE
        )
        candidate["carryspan-logic.json"]["tests"].pop()
        with self.assertRaises(ValueError):
            score.check_logic(candidate)

    def test_registered_control(self):
        from . import proof

        for flip in (True, False):
            translated = [proof.translate(i, flip) for i in range(256)]
            valid = [i for i, j in enumerate(translated) if j != 255]
            self.assertEqual(valid, [*range(27), *range(128, 153), 192, 193])
            self.assertEqual(len({translated[i] for i in valid}), len(valid))
            for i in range(16):
                self.assertEqual(translated[i + 128], translated[i] + 128)
                self.assertEqual(translated[i] % 4, i % 4)
