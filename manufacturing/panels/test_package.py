"""Apply negative controls to an actual pair of TT archives."""

import json
import unittest
from copy import deepcopy

from manufacturing.records import formatted

from . import package as kit
from . import verify_kit as v


class Packaging(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = kit.payload("base")
        cls.fields = json.loads(cls.parts["review.json"])

    def test_reports(self):
        records, other = v.audit(self.parts)
        self.assertEqual([len(x) for x in records.values()], [96, 96])
        self.assertNotEqual(v.h(other), self.fields["gds_sha256"])
        self.assertEqual(v.h(other), self.fields["diagnostic_gds_sha256"])

    def test_release(self):
        for key, value in [
            ("layout", "exchange"),
            ("decision", "READY"),
            ("approved_for_submission", True),
            ("operator_authorized", True),
            ("physical_observations", 1),
            ("tiles", "1x1"),
        ]:
            other = dict(self.parts)
            other["review.json"] = formatted({**self.fields, key: value})
            with self.subTest(key=key), self.assertRaises(ValueError):
                v.identity(other)

    def test_tamper(self):
        for k in [
            "source/src/project.v",
            "original/repeat.zip",
            "checks/deep.json",
            "signoff/records.zip",
            "signoff/base-manifest.json",
            "diagnostic/rectangles.json",
            "models/routed.v",
            "operator/bench/panels/catalog.json",
            "experiment/forecast.json",
        ]:
            parts = self.parts | {k: self.parts[k] + b"\n"}
            with self.subTest(path=k), self.assertRaises(ValueError):
                v.identity(parts)
            anchors = deepcopy(json.loads(parts["anchors.json"]))
            anchors[k] = v.h(parts[k])
            with self.subTest(path=k), self.assertRaises(ValueError):
                v.identity(parts | {"anchors.json": formatted(anchors)})

    def test_dual_inventory_and_holds(self):
        for key in v.MATCHED:
            parts = kit.payload(key)
            source = json.loads(parts["review.json"])
            self.assertEqual((source["vectors"], source["gate_checks"]), (306, 54272))
            self.assertEqual(v.identity(parts)[0], key)
            for entry in (
                "operator/firmware/stopped.py",
                "operator/bench/crossover/report.py",
                "operator/bench/panels/estimates.py",
                "diagnostic/loading/rational.py",
                f"diagnostic/loading/records/{key}.json.gz",
                "experiment/plan.md",
                "diagnostic/response.json",
                "experiment/orders/records/orders.csv",
                f"operator/bench/mixed/readback/{key}/scans.txt.gz",
            ):
                with (
                    self.subTest(mode=key, target=entry),
                    self.assertRaises(ValueError),
                ):
                    v.identity(parts | {entry: parts[entry] + b"\n"})
            with self.assertRaises(ValueError):
                v.identity(
                    parts
                    | {
                        "review.json": formatted(
                            {**source, "approved_for_submission": True}
                        )
                    }
                )

    def test_exclusion(self):
        for f in ["/tmp/a", "../tmp/check", "test/./case", "a\\b", "x//y"]:
            with self.assertRaises(ValueError):
                v.name(f)
        self.assertNotIn(b"  push:", self.parts["source/.github/workflows/gds.yaml"])
        self.assertEqual(
            {k for k in self.parts if k.startswith("original/")},
            {"original/tt_submission.zip", "original/repeat.zip"},
        )
        self.assertFalse(any(k.endswith(".gds") for k in self.parts))
