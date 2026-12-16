"""Adversarial tests for directional margins and the two-layout requirement."""

import unittest

from . import chains as c
from . import findings as f
from . import stage as s
from . import support as u


class Margins(unittest.TestCase):
    def setUp(self):
        self.layouts = {}
        self.controllers = {}
        for mode in c.PAIRS:
            positions = s.positions(mode)
            row = {
                i: (700000, 700000) if j == 2 else (800000, 800000)
                for i, j in positions.items()
            }
            self.layouts[mode] = {k: row.copy() for k in f.CORNERS}
            self.controllers[mode] = dict.fromkeys(f.CORNERS, 500000)

    def check(self):
        return u.intervals(self.layouts, u.ARMS[1], self.controllers)

    def test_thresholds(self):
        q = self.check()
        self.assertEqual(q[0]["strict_fs"], 100000)
        self.assertEqual(f.classify(q, "strict_fs"), "binary")
        self.assertEqual(f.classify(q, "strict_fs", 100000), "no")
        self.controllers["exchange4"]["ss"] = 650000
        self.assertEqual(f.classify(self.check(), "strict_fs"), "no")
        self.assertEqual(f.classify(self.check(), "interval_fs"), "binary")
        self.controllers["exchange4"]["tt"] = 750000
        self.assertEqual(f.classify(self.check(), "interval_fs"), "no")
        self.assertEqual(f.classify(None, "strict_fs"), "unresolved")

    def test_no_shared_period_despite_local_margins(self):
        for layout in self.layouts["exchange4"].values():
            for lane, (lo, hi) in list(layout.items()):
                layout[lane] = lo + 250000, hi + 250000
        result = self.check()
        self.assertEqual(f.classify(result, "local_fs"), "binary")
        self.assertEqual(f.classify(result, "strict_fs"), "no")
        self.assertEqual(result[0]["interval_fs"], -150000)
        _, summary = f.pairs(self.layouts, u.ARMS[1], self.controllers)
        self.assertEqual([summary[m] for m in c.PAIRS], ["binary"] * 2)

    def test_disagree_one_corner(self):
        for i, j in s.positions("exchange4").items():
            if j == 3:
                self.layouts["exchange4"]["ss"][i] = (600000, 600000)
        self.assertEqual(f.classify(self.check(), "strict_fs"), "no")
        _, summary = f.pairs(self.layouts, u.ARMS[1], self.controllers)
        self.assertTrue(summary["ss"]["wide_flip"])
        self.assertEqual(summary["ss"]["local_flips"], 2)
        self.assertFalse(summary["tt"]["worst_flip"])

    def test_endpoint_bounds(self):
        self.layouts["four"]["ff"][10] = (690000, 775000)
        interval = self.check()[0]
        self.assertEqual(interval["interval_fs"], 25000)
        self.assertEqual(interval["control_fs"], 190000)
        self.assertEqual(interval["local_fs"], 25000)
        self.assertEqual(f.classify(self.check(), "strict_fs"), "no")
        self.layouts["four"]["ff"][10] = (690000, 710000)
        self.assertEqual(self.check()[0]["strict_fs"], 90000)

    def test_bad_trial(self):
        for word in (0, 1, 65535):
            with self.assertRaises(ValueError):
                u.identity(word, 7)
        self.assertEqual(u.identity(717, 1)["states"], [2, 3, 28])
        self.assertEqual(list(u.words((1 << 65535) | 7)), [0, 1, 2, 65535])
