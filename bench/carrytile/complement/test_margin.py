"""Keep the original menus frozen. Break constructions and test the upper bounds."""

import copy
import json
import unittest

from . import margin as search
from . import verify_margin as proof


class Margin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(search.OUTPUT.read_bytes())
        cls.old = json.loads((search.ROOT / "simultaneous.json").read_bytes())[
            "representatives"
        ]
        cls.bounds = proof.verify(cls.doc)

    def test_reproduction(self):
        self.assertEqual(self.doc, search.compute())
        self.assertEqual(
            self.old,
            json.loads((search.ROOT / "simultaneous.json").read_bytes())[
                "representatives"
            ],
        )

    def test_tradeoffs(self):
        expected = {
            "six": (200, [190, 191, 192, 193, 194, 196], 50, 96),
            "eight": (196, [190, 191, 192, 193, 194, 195, 197], 49, 0),
            "universal": (156, [374, 375, 376], 33, 0),
        }
        for label, (old, budgets, minimum, misses) in expected.items():
            with self.subTest(label=label):
                got = self.bounds[label]
                self.assertEqual(got["baseline_bytes"], old)
                self.assertEqual(got["no_balanced_octet"], 44)
                self.assertEqual([pt["pairs"] for pt in got["points"]], budgets)
                for cost in range(budgets[0], budgets[-1] + 2):
                    bank = search.menu(self.doc, label, cost)
                    actual = sum(map(len, bank))
                    self.assertEqual(actual, max(b for b in budgets if b <= cost))
                    step = budgets.index(actual)
                    self.assertEqual(
                        got["points"][step],
                        {
                            "pairs": actual,
                            "transactions": 16 * actual,
                            "strong_rows": minimum + step,
                            "strong_bytes": 297 + minimum + step,
                            "additional_layout_misses": misses,
                        },
                    )
                with self.assertRaisesRegex(ValueError, "insufficient"):
                    search.menu(self.doc, label, budgets[0] - 1)

    def test_local_impossibilities(self):
        self.assertEqual(len(proof.legal_octets(4)), 12)
        self.assertTrue(all(q & 32 and not q & 16 for q in proof.legal_octets(4)))
        self.assertEqual(
            proof.local_cost("universal", 4, 3, []), (None, "missing bypass agreement")
        )
        self.assertEqual(
            proof.local_cost("universal", 7, 4, []), (None, "no balanced octet")
        )
        self.assertEqual(proof.local_cost("universal", 3, 3, [])[0], 4)
        self.assertEqual(proof.local_cost("universal", 36, 3, [])[0], 4)
        self.assertEqual(proof.local_cost("universal", 98, 3, [])[0], 3)

    def test_reject_weak_but_visible(self):
        changed = copy.deepcopy(self.doc)
        changed["schedules"]["universal"]["primary"][0] = self.old["universal"][0]
        with self.assertRaisesRegex(ValueError, "upper bounds"):
            proof.verify(changed)

    def test_reject_mispriced_upgrade(self):
        changed = copy.deepcopy(self.doc)
        changed["schedules"]["six"]["upgrades"][-1]["extra"] = 1
        with self.assertRaisesRegex(ValueError, "mispriced"):
            proof.verify(changed)

    def test_wrong_claim(self):
        with self.assertRaisesRegex(ValueError, "claim"):
            proof.verify(dict(self.doc, physical=True))
        with self.assertRaisesRegex(ValueError, "identity"):
            proof.verify(dict(self.doc, source_sha256="0" * 64))
