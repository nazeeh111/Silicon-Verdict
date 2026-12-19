"""Exhaustive small checks of rank order, shared choices, pairing and exclusions."""

import unittest
from itertools import combinations_with_replacement, product

from . import cohort as c
from . import comparison as x
from . import readout, verify
from .test_slices import synthetic


class Verify(unittest.TestCase):
    def test_extrema(self):
        for limits in product(combinations_with_replacement((1, 2, 3), 2), repeat=4):
            box = dict(zip(c.NAMES, limits, strict=True))
            outcome = x.costs(box)
            cases = list(product(*(range(l, h + 1) for l, h in limits)))
            for i, m in enumerate(c.NAMES):
                margins = [p[i] - min(p) for p in cases]
                self.assertEqual(outcome[m], [min(margins), max(margins)])
            for a, b in x.PAIRS:
                i, j = c.NAMES.index(a), c.NAMES.index(b)
                earlier = all(k[i] < k[j] for k in cases)
                later = all(k[i] > k[j] for k in cases)
                self.assertEqual(x.relation(box, a, b), int(later) - int(earlier))

    def test_crossing(self):
        series, meta, job, info = synthetic()
        ref = readout.read(series, meta, job, info)
        verify.independent(series, meta, ref)
        verify.controls(ref, "global")
        with self.assertRaisesRegex(ValueError, "control veto"):
            verify.controls(ref, "local")
        ref["lanes_fs"][3][0] += 1
        with self.assertRaisesRegex(ValueError, "arrival"):
            verify.independent(series, meta, ref)

    def test_veto_and_pairs(self):
        panel = x.slices.read()["panels"]

        def held(lo, hi):
            return {"qualified": True, "intervals_fs": [[lo, hi]] * 8}

        a = x.record(panel["four/a"], held(1000, 2000))
        b = x.record(panel["exchange4/a"], dict(held(1000, 2000), qualified=False))
        pair = x.join(a, b)
        self.assertEqual(pair["combined"], "veto")
        self.assertTrue(all(v is None for v in pair["cost_fs"].values()))
        self.assertEqual(x.ordered([pair["comparison"]])["veto"], 6)
        self.assertEqual(a["pair_forecast"], "overlap")
        self.assertEqual(x.limits([None, None])["range_fs"], None)
        self.assertEqual(x.limits([[4, 12], None, [5, 8]])["sum_fs"], [9, 20])

    def test_fixed_forecast(self):
        selected = x.slices.read()["panels"]

        def given(m, sign):
            meta = selected[m + "/b"]
            d = {
                name: i + 1
                for i, name in enumerate(("skew", "binary", "signed", "direct"))
            }
            if sign < 0:
                d["binary"], d["skew"] = d["skew"], d["binary"]
            row = {
                "intervals_fs": [[d[k["method"]]] * 2 for k in meta["lanes"]],
                "qualified": True,
            }
            return x.record(meta, row)

        pair = x.join(given("four", 1), given("exchange4", -1))
        self.assertEqual(pair["combined"], "supported")
        self.assertEqual(pair["comparison"]["binary/skew"], "reversal")
        self.assertEqual(pair["cost_fs"]["binary"], [1, 1])
        self.assertEqual(pair["cost_fs"]["direct"], [6, 6])
        self.assertEqual(
            x.join(given("four", -1), given("exchange4", -1))["combined"], "opposite"
        )
