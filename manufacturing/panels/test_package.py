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
