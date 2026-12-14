"""Timing-reader fault injection and precision checks."""

import gzip
import json
import unittest
from copy import deepcopy

from ..pulses import replay as previous
from . import check, inventory


class Reader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = previous.plans()[0]["calibration"]
        with gzip.open(previous.controls.BASE / "calibration-paths.json.gz") as f:
            cls.raw = json.load(f)
        cls.queries = previous.requests(cls.plan)[2]
        cls.k = next(iter(cls.raw))
        cls.desc = cls.queries[cls.k][0]

    def test_original_maximum_reports(self):
        self.assertEqual(len(self.raw), 312)
        for k, text in self.raw.items():
            self.assertEqual(
                check.report(text, self.queries[k][0], "max")["status"], "exact"
            )

    def fixture(self, mode="min", margin=-12000, arrival=1_100_000.125):
        doc = json.loads(self.raw[self.k])
        row = doc["checks"][0]
        row["path_type"] = mode
        t = 200_000
        row["target_clock_path"][-1]["arrival"] = t * 1e-15
        row["source_path"][-1]["arrival"] = row["data_arrival_time"] = arrival / 1e15
        row["margin"] = margin / 1e15
        sign = 1 if mode == "max" else -1
        row["crpr"] = sign * 1e-10
        need = t + sign * (100_000 - margin - 250000) + (20_000_000 if sign > 0 else 0)
        row["required_time"] = need / 1e15
        row["slack"] = sign * (need - arrival) / 1e15
        return doc

    def test_delete_negative_hold_benefit_and_round_outward(self):
        for hold, expected in ((-12000, 899000), (13000, 886000), (0, 899000)):
            with self.subTest(hold=hold):
                data = self.fixture(margin=hold)
                self.assertEqual(
                    check.report(json.dumps(data), self.desc, "min")["limit_fs"],
                    expected,
                )
        self.assertEqual(
            check.report(json.dumps(self.fixture("max", 100000)), self.desc, "max")[
                "limit_fs"
            ],
            1001001,
        )

    def test_direction_mandatory(self):
        with self.assertRaises(ValueError):
            check.report(self.raw[self.k], self.desc, "min")
        for direction in ("min", "max"):
            data = self.fixture(direction)
            row = data["checks"][0]
            pin = row["source_path"][1]
            pin["sv_transition"] = "v" if pin["sv_transition"] == "^" else "^"
            self.assertEqual(
                check.report(json.dumps(data), self.desc, direction),
                {"status": "divergent"},
            )
            self.assertEqual(
                check.report('{"checks":[]}', self.desc, direction),
                {"status": "missing"},
            )

    def test_bad_slack_clock_or_constraint(self):
        for name in (
            "slack",
            "required_time",
            "margin",
            "crpr",
            "data_arrival_time",
            "multi_cycle_path",
        ):
            data = self.fixture()
            data["checks"][0][name] = 0
            with self.subTest(field=name), self.assertRaises(ValueError):
                check.report(json.dumps(data), self.desc, "min")
        data = self.fixture()
        data["checks"][0]["target_clock_path"][-1]["pin"] = "another/CLK"
        with self.assertRaises(ValueError):
            check.report(json.dumps(data), self.desc, "min")

    def test_lost_chain_has_no_secondary_credit(self):
        fixed = deepcopy(inventory.locked()["calibration"])
        key = "fir35_conventional"
        c = fixed["comparisons"][key]
        choice = c["stored"]
        points = {}
        for name, g in c["evaluations"]["stored"]["sdf"].items():
            prefix = f"{key}/stored/{name}/"
            for i, lane in enumerate(c["lanes"]):
                points[prefix + str(lane)] = g[i]
            for i, k in enumerate(choice["control_paths"]):
                points[prefix + "control" + str(i)] = g[-1]
        r = check.trial(fixed, key, "stored", choice, points)
        self.assertTrue(r["joint"]["0"]["uncertainty"]["25"]["passes"])
        for k in points:
            bad = check.trial(fixed, key, "stored", choice, dict(points, **{k: None}))
            self.assertIsNone(bad["joint"])
            self.assertIsNone(bad["sta"])
