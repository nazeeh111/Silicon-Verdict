"""Negative controls for the executed command replay."""

import unittest

from ..period.test_model import numbers
from . import check, replay


def limits(p):
    return {c: p * 1000 for c in check.m.CORNERS}


class Pulses(unittest.TestCase):
    def test_keep_H_with_own_controls(self):
        first = (numbers(1000, 1000, 1600, 1600), limits(900))
        second = (numbers(1400, 1400, 1700, 1700), limits(1300))
        v = check.score([first, second], "direct")
        self.assertEqual((v["control_fs"], v["separation_fs"]), (100000, 200000))
        self.assertTrue(v["sensitivity"]["25"]["qualifies"])
        self.assertFalse(v["sensitivity"]["50"]["qualifies"])
        self.assertEqual(v["sensitivity"]["25"]["intervals"]["ss"]["lower_fs"], 1425000)

    def test_one_setting_per_corner(self):
        first = (numbers(1000, 1000, 1275, 1275), limits(900))
        second = (numbers(1400, 1400, 1700, 1700), limits(1300))
        for item in (first, second):
            self.assertTrue(
                check.score([item], "direct")["sensitivity"]["25"]["qualifies"]
            )
        self.assertFalse(
            check.score([first, second], "direct")["sensitivity"]["0"]["literal"]
        )

    def test_literal_interval_insufficient(self):
        model = (numbers(1050, 1250, 1600, 1600), limits(1000))
        v = check.score([model], "direct")["sensitivity"]["25"]
        self.assertTrue(v["literal"])
        self.assertFalse(v["qualifies"])

    def test_distinguish_setup_from_late_arrival(self):
        plan = replay.plans()[0]["later"]
        x = plan["comparisons"]["sub_graph"]["chosen"]["executed"]
        detail = check.arrivals(x, None)["ff"]
        self.assertEqual(detail["midpoint_twice_fs"], 2599000)
        for r, t in zip(detail["slow"], (1220000, 1196000), strict=True):
            self.assertFalse(r["sdf_arrival_late"])
            self.assertTrue(r["sdf_setup_clears"])
            self.assertEqual(r["sdf_arrival_fs"][1], t)

    def test_missing_control(self):
        doc = replay.plans()[0]["later"]
        cls = doc["logic"]["census"][1]["classes"][2]
        cls["controls"].pop()
        with self.assertRaisesRegex(ValueError, "missing reference"):
            check.audit_groups(doc["logic"])

    def test_changed_bit(self):
        plans, parts = replay.plans()
        old, rows = check.baseline.lock()
        doc = plans["later"]
        case = "sub_graph"
        r = doc["comparisons"][case]
        r["chosen"]["executed"]["output"] = 5
        with self.assertRaisesRegex(ValueError, "optimal word"):
            check.rerank(
                old["later"]["comparisons"][case],
                r,
                rows[case],
                parts[case],
                doc["logic"],
            )

    def test_divergent_control_withholds_credit(self):
        plan = replay.plans()[0]["later"]
        case = "sub_graph"
        row = plan["comparisons"][case]
        limits = check.audit_groups(plan["logic"])
        values = {
            v: {"status": "exact", "required_fs": 2000000, "arrival_fs": 1700000}
            for v in replay.requests(plan)[1]
        }
        values["sub_graph/executed/ff/edges[3]"] = {"status": "divergent"}
        result = check.verdict(row, "executed", case, values, limits)
        self.assertTrue(result["sdf"]["sensitivity"]["25"]["qualifies"])
        self.assertFalse(result["usable"])
        self.assertIsNone(result["joint"])


if __name__ == "__main__":
    unittest.main()
