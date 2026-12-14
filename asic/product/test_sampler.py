"""Prove boundary behavior with exact ties, crossed replicas and small partitions."""

import unittest
from itertools import product
from types import SimpleNamespace

from manufacturing.comparison import CORNERS

from . import panel, sampler


class Test(unittest.TestCase):
    def test_partition(self):
        groups = []
        for n in (3, 5, 7, 11):
            groups.append(
                [
                    SimpleNamespace(
                        mask=sum(1 << i for i in range(256) if i % n == a), key=a
                    )
                    for a in range(n)
                ]
            )
        allowed = sum(1 << i for i in range(256) if i % 5)
        table = {}
        for members in product(*groups):
            mask = allowed
            for item in members:
                mask &= item.mask
            if mask:
                table[tuple(m.key for m in members)] = mask
        self.assertEqual(
            {
                tuple(m.key for m in items): mask
                for mask, items in sampler.split(groups, allowed)
            },
            table,
        )
        self.assertRaises(ValueError, sampler.tree, groups[0] + [groups[0][0]])
        self.assertEqual(list(sampler.split([[]], allowed)), [])

    def test_corner_margins(self):
        a = [(300000, 310000), (270000, 301000)]
        b = [(360000, 380000), (370000, 410000)]
        floors = dict.fromkeys(CORNERS, 200000)
        periods = {k: a + b for k in CORNERS}
        s = sampler.bounds(periods, floors)
        self.assertEqual(s["score_fs"], 50000)
        self.assertFalse(s["strict_25ps"])
        self.assertEqual(s["winner"], 0)
        self.assertTrue(s["positive"])
        b[0] = (360001, 380000)
        swapped = sampler.bounds({c: b + a for c in CORNERS}, floors)
        self.assertEqual(swapped["winner"], 1)
        self.assertTrue(swapped["strict_25ps"])
        floors["ff"] = 270000
        self.assertFalse(sampler.bounds(periods, floors)["positive"])
        periods["tt"] = b + a
        self.assertLess(sampler.bounds(periods, floors)["score_fs"], 0)

    def test_reversed_copies(self):
        first = [150000, 300000]
        second = [220000, 215000]
        forecasts = {
            "ideal": {"first": 2, "second": 4, "decision": "first"},
            "tie": {"first": 9, "second": 9, "decision": "tie"},
        }
        item = panel.contrast(first, second, 70000, forecasts)
        self.assertEqual(item["order"], 1)
        self.assertEqual(item["separation_fs"], -70000)
        self.assertEqual(item["predictions"]["ideal"]["test"], "reversal")
        self.assertEqual(item["predictions"]["ideal"]["excess_fs"], 80000)
        self.assertIsNone(item["predictions"]["tie"]["excess_pct"])
        self.assertTrue(item["larger_clears_25ps"])
        self.assertFalse(item["all_copies_clear_25ps"])
        missing = {"x": {"first": None, "second": 3, "decision": "unresolved"}}
        self.assertIsNone(
            panel.contrast(second, first, 40000, missing)["predictions"]["x"][
                "excess_fs"
            ]
        )
