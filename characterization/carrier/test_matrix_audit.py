"""Exercise paired controls on a copy of an actual archived Sparse response."""

import unittest
from copy import deepcopy

from . import matrix_audit as m


class Delta(unittest.TestCase):
    def setUp(self):
        self.original = m.c.layout("tt", "slice", "probe", clocks=True)
        self.mock = deepcopy(self.original)
        self.mock["run"]["run"] = "test-duplicate"
        self.mock["report"]["initialization"] = {
            "selective": m.recording.table()["joint-tt-slice-probe"]["selective_sha256"]
        }

    def check(self):
        return m.delta(self.original, self.mock)

    def test_zero(self):
        a = self.check()
        self.assertEqual(
            (a["samples"], a["local_edges"], a["max_local_delta_fs"]), (144, 360, 0)
        )
        self.assertEqual((a["changes"], a["flags"]), ([], []))

    def test_missing(self):
        self.mock["states"]["81"][2] = None
        self.mock["clocks"]["81"]["rises_fs"].pop()
        self.mock["score"]["classification"] = "invalid"
        a = self.check()
        self.assertEqual(
            a["changes"], [[81, 2, self.original["states"]["81"][2], None]]
        )
        self.assertEqual(
            a["flags"], ["sample_change", "decision_change", "clock_order"]
        )
        self.assertEqual(a["malformed"], ["81"])

    def test_clock_delta(self):
        self.mock["clocks"]["105"]["falls_fs"][1] -= 10_000
        self.mock["terminal"]["period_fs"] += 10_000
        self.assertEqual(self.check()["flags"], [])
        self.mock["clocks"]["105"]["falls_fs"][1] -= 1
        self.mock["terminal"]["period_fs"] += 1
        a = self.check()
        self.assertEqual(a["flags"], ["delivered_change", "local_change"])
        self.assertEqual(a["local_peak"], ["105", "falls_fs", 1, -10001])
        self.assertEqual(
            a["signed_terminal_delta_fs"],
            {"period": 10001, "first_high": 0, "second_high": 0, "gap": 0},
        )

    def test_mixed(self):
        self.mock["name"] = "joint-ss-slice-guard.json"
        with self.assertRaisesRegex(ValueError, "unmatched"):
            self.check()
