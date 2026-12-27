"""Negative controls for the two-lane coverage and minimum claims."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from . import simultaneous as S
from . import verify_simultaneous as I


class BothLanes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = json.loads(
            (Path(__file__).resolve().parent / "records/simultaneous.json").read_bytes()
        )

    def test_certificate(self):
        self.assertEqual(S.compute(), self.table)
        self.assertEqual(I.verify(self.table), 143616)
        self.assertEqual(
            self.table["coverage"]["six"]["counts"]["transfer"]["sum_copy"], 1029
        )
        self.assertEqual(self.table["coverage"]["eight"]["pair_count"], 190)
        self.assertEqual(self.table["coverage"]["universal"]["pair_count"], 374)

    def test_single_pair(self):
        # Bit 0 propagates, bit 1 stops the carry. Only one branch can
        # expose them together in a single complementary pair.
        for q in range(4):
            self.assertIn(S.visible(1, [q], 0, 1), ("no_sum_copy", "sum_no_copy"))
        self.assertEqual(S.visible(1, [0, 1], 0, 1), "sum_copy")
        self.assertEqual(S.visible(1, [0], None, 1), "absent")

    def test_inactive_and_bad_records(self):
        with self.assertRaisesRegex(ValueError, "inactive"):
            S.visible(0, [0], 0, 1)
        for values in ([], [True], [-1], [1 << 32]):
            with self.assertRaisesRegex(ValueError, "representatives"):
                I.validate_words(0, values)
        for label in ("schema", "old_results", "new_gate_simulation"):
            with self.assertRaises(ValueError):
                I.verify({**self.table, label: "invalid"})
        bad = deepcopy(self.table)
        bad["coverage"]["eight"]["missing_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "miss list"):
            I.verify(bad)

    def test_stopping_bit(self):
        # The first zero matters even with high propagate bits set.
        for k in range(33):
            p = 0xFFFFFFFF if k == 32 else 0xFFFFFFFF ^ (1 << k)
            for q in (0, 0x55555555, 0xFF00FF00, 0x7FFFFFFF, 0xFFFFFFFF):
                z = min(k, 31)
                targets = 1 | (1 << z)
                mask = I.direct(p, q, 0, False) & targets
                self.assertEqual(
                    S.visible(p, [q], 0, z).startswith("sum_"), mask in (0, targets)
                )

    def test_minimum(self):
        choices = self.table["representatives"]
        self.assertEqual(len(choices["eight"][85]), 3)
        bad = deepcopy(self.table)
        bad["representatives"]["eight"][85].pop()
        with self.assertRaisesRegex(ValueError, "shortfall|not minimal"):
            I.verify(bad)
        for m in (0, 1):
            defect = deepcopy(self.table)
            if m == 0:
                defect["representatives"]["eight"][31][0] = 0
            else:
                defect["physical"] = True
            with self.assertRaises(ValueError):
                I.verify(defect)

    def test_reject_unsupported_extension(self):
        self.assertEqual(I.portable_min(0x7FFFFFFF, 31), 4)
        self.assertEqual(I.portable_min(0xFFFFFFFF, 32), 3)
        # Four nominal pairs copied from the same word do not satisfy the contract.
        x = self.table["representatives"]["universal"][31][0]
        with self.assertRaisesRegex(ValueError, "duplicated"):
            I.validate_words(0x7FFFFFFF, [x] * 4)
        positions, _ = I.validate_words(0x7FFFFFFF, [x])
        with self.assertRaisesRegex(ValueError, "missed future pair"):
            I.portable(positions, 31)


if __name__ == "__main__":
    unittest.main()
