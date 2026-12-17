"""Challenge calibration control minimality, mixed signs and score weighting."""

import json
import unittest
from copy import deepcopy
from fractions import Fraction as Q
from itertools import product

from . import gain, local_errors, verify_local, weighting


class LocalErrors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = verify_local.reconstruct()
        cls.doc = json.loads(local_errors.DEST.read_bytes())
        cls.tables = cls.doc["assignments"]

    def test_all_words(self):
        self.assertEqual(local_errors.certificate(), self.doc)
        self.assertEqual(
            verify_local.verify(self.doc, self.evidence), ([[22]], [[22, 24]])
        )
        self.assertEqual(
            [r["choose09"] for r in self.tables],
            [list(p) for p in product((0, 1), repeat=3)],
        )
        self.assertEqual(
            [i for i, r in enumerate(self.tables) if r["lower"][0] < 0], [1, 3, 5, 7]
        )
        self.assertEqual(self.tables[0]["upper"], [0, 0])
        self.assertLess(self.tables[5]["nominal"][1], 0)
        self.assertGreater(self.tables[5]["upper"][0], 0)
        self.assertGreater(self.tables[2]["lower"][0], 0)

    def test_one_label_at_a_time(self):
        ratios = gain.data()[0][gain.PAIR]

        def action(k, u):
            return 7 if gain.multiplier(u) <= ratios[k] else 9

        self.assertEqual([action(k, Q(0)) for k in [24, 12, 22]], [9, 7, 7])
        self.assertEqual(action(22, Q(1, 1000)), 9)
        self.assertEqual(action(24, Q(-17, 10000)), 7)
        self.assertEqual(action(22, Q(837965939, 10**12)), 7)
        self.assertEqual(action(22, Q(837965940, 10**12)), 9)
        self.assertEqual(action(24, Q(-1663507310, 10**12)), 7)
        self.assertEqual(action(24, Q(-1663507309, 10**12)), 9)

    def test_mutated_records(self):
        for path, value in [
            (("project_devices",), 1),
            (("approves_fabrication",), True),
            (("anchor_order",), [12, 22, 24]),
            (("all_minimum_weak",), [[24]]),
            (("all_minimum_strict",), [[22]]),
            (("assignments", 0, "nominal"), [0, 1]),
            (("assignments", 1, "upper"), [0, 1]),
            (("assignments", 2, "lower"), [162323575, 162323576]),
            (("assignments", 5, "decision_07"), 0),
            (("assignments", 5, "choose09"), [1, 1, 1]),
        ]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                doc = deepcopy(self.doc)
                section = doc
                for key in path[:-1]:
                    section = section[key]
                section[path[-1]] = value
                verify_local.verify(doc, self.evidence)

    def test_three_normalizations(self):
        ledger = json.loads(weighting.PATH.read_bytes())
        self.assertEqual(weighting.audit(), ledger)
        self.assertEqual(weighting.check_decimal(ledger), 2040)
        with self.assertRaises(ValueError):
            ledger["selected_means"]["mean_C_x1e19"]["Fit"] = [0, 1]
            weighting.check_decimal(ledger)


if __name__ == "__main__":
    unittest.main()
