"""The missing timer cannot be restored by the supplemental comparison."""

import copy
import unittest

from . import audit_timeout as audit
from . import timeout as t


class Timeout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panels, cls.task, cls.choices, cls.recorded = t.load()
        cls.selected = cls.choices[t.CASE]
        cls.proof = t.certificate(cls.task, cls.selected)

    def test_dominance_and_noncompletion(self):
        self.assertEqual(
            audit.check_missing(self.proof, self.task, self.selected), 248254
        )
        self.assertEqual(len(self.panels), 87)
        self.assertNotIn(t.CASE, self.panels)
        self.assertTrue(
            all(v["full_mean_delta_pp"] is None for v in self.recorded.values())
        )
        self.assertFalse(self.task[t.METHOD]["right"])
        self.assertFalse(self.task[t.METHOD]["target"])
        self.assertEqual(
            self.selected["pair_conventional"], self.selected["pair_learned"]
        )

    def test_unsafe_radius(self):
        for step in (-1, 1):
            proof = copy.deepcopy(self.proof)
            proof["last_safe_ppm"] += step
            with self.assertRaisesRegex(ValueError, "unsafe bracket"):
                audit.check_missing(proof, self.task, self.selected)

    def test_changed_loss(self):
        for label, col, value in [
            ("digits", "right_tt", "2772161"),
            ("digits", "target", "2772161"),
            ("digits", "right_issues", "[]"),
            ("digits", "right_failure", '{"missing":true,"reason":"DRC"}'),
            ("digits", "left", ""),
            ("signed", "right_issues", '["failed"]'),
            ("digits", "mapped", self.task["signed"]["mapped"]),
        ]:
            task = copy.deepcopy(self.task)
            task[label][col] = value
            with self.subTest(label=label, col=col), self.assertRaises(ValueError):
                t.inspect(task)

    def test_selected_or_aliased_missing(self):
        for update in (
            {"learned": "digits"},
            {"pair_learned": "skew"},
            {"analytic": "signed"},
        ):
            with self.assertRaises(ValueError):
                t.certificate(self.task, {**self.selected, **update})

    def test_inconclusive_lower_bound(self):
        task = copy.deepcopy(self.task)
        task[t.METHOD]["left"] = self.task["skew"]["target"]
        with self.assertRaisesRegex(ValueError, "dominance"):
            t.certificate(task, self.selected)

    def test_witness_damage(self):
        with self.assertRaisesRegex(ValueError, "nonattaining"):
            audit.exhaustive([(5, 10), (10, 7)], 0, 1, 50_000, [0, 0])
        with self.assertRaisesRegex(ValueError, "illegal"):
            audit.exhaustive([(5, 10), (10, 7)], 0, 1, 50_000, [4, 0])

    def test_independent_case_corruption(self):
        proof = copy.deepcopy(self.proof)
        proof["gap_fs_times_million"][0] -= 1
        with self.assertRaisesRegex(ValueError, "unsafe bracket"):
            audit.check_missing(proof, self.task, self.selected)


if __name__ == "__main__":
    unittest.main()
