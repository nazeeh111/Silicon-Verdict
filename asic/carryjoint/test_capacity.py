"""Stress the proof rule with independent integer arithmetic and the failed budgets."""

import copy
import json
import unittest
from itertools import product

from asic.carryspan import verify_mixed

from . import capacity, certify


class Bound(unittest.TestCase):
    def setUp(self):
        layouts = json.loads((certify.ROOT / "64/trial-book.json").read_bytes())[
            "layouts"
        ]
        self.block = layouts["carryflipjoint"]["analysis"]["rise"]
        self.lanes = [set(group) for group in self.block["lanes"]]

    def test_bit_counts(self):
        # Every nonempty subset of eight lanes plus the empty set.
        masks = [sum(1 << x for x in range(256) if x >> i & 1) for i in range(8)]
        for first in product(range(4), repeat=4):
            weights = (*first, *reversed(first))
            slow = sum(
                min(3, sum(w for i, w in enumerate(weights) if x >> i & 1))
                for x in range(256)
            )
            self.assertEqual(capacity.capped(masks, weights), slow)

    def test_incomplete_certificate(self):
        with self.assertRaises(ValueError):
            verify_mixed.certify(self.lanes, self.block)
        limits = certify.original_bounds(self.lanes)
        for p, b in ((2, 25), (6, 17)):
            row = self.block["frontier"][p]
            self.assertEqual((limits[p], row["broadcast"], row["unit"]), (b, b + 1, 3))
            for key, value in (
                ("unit", 2),
                ("unit", 4),
                ("unit", 3.0),
                ("prices", [0] * 8),
                ("chosen", row["chosen"][:-1]),
            ):
                changed = copy.deepcopy(self.block)
                changed["frontier"][p][key] = value
                with self.subTest(budget=p, field=key), self.assertRaises(ValueError):
                    verify_mixed.certify(self.lanes, changed, extended=True)

    def test_small_exhaustive(self):
        # Cross-check against every choice of up to three broadcasts and four lanes.
        for lanes in (
            [[0, 2], [0, 1], [1, 2], [0, 1, 2]],
            [[0], [1], [2], [0, 2]],
            [[0, 1], [1, 2], [0, 2], [1]],
        ):
            sets = [set(s) for s in lanes]
            table = capacity.extended(sets, [])
            for p, row in enumerate(table):
                legal = [
                    q.bit_count()
                    for q in range(8)
                    if all(sum(1 - (q >> k & 1) for k in lane) <= p for lane in lanes)
                ]
                self.assertEqual(min(legal), row["broadcast"])
