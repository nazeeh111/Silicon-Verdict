import csv
import json
import unittest
from io import StringIO
from .audit import audit, verify
from .decision import combine, passed, summarize
from .study import HERE


class TestDecision(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads((HERE / "replay.json").read_bytes())
        self.files = json.loads((HERE / "manifest.json").read_bytes())["files"]
        self.first = self.doc["results"]["common-phase_two"]

    def test_strict_transfer(self):
        x, y = [
            r
            for r in csv.DictReader(StringIO(audit().decode()))
            if r["mode"] == "common" and r["pair"] == "add_search"
        ]
        for row in (x, y):
            for k in (
                "sta_pair_fs",
                "sdf_pair_fs",
                "sdf_reference_fs",
                "sta_reference_fs",
            ):
                row[k] = "50001"
        self.assertTrue(passed(combine([x, y])["both"]))
        y["sta_reference_fs"] = "50000"
        self.assertTrue(passed(combine([x])["both"]))
        self.assertFalse(passed(combine([x, y])["both"]))
        self.assertTrue(passed(combine([x, y])["both_pair_only"]))
        y["sta_reference_fs"] = ""
        self.assertIsNone(combine([x, y])["both"])
        y["order"] = "challenger"
        with self.assertRaises(ValueError):
            combine([x, y])

    def test_no_positive_radius(self):
        report = json.loads(summarize(audit()))
        self.assertEqual(report["additional_decisions"], 0)
        self.assertIsNone(report["transfer"]["radius_supremum_fs"])
        self.assertEqual(report["phase_four_area"]["passes"]["sta"], 2)
        self.assertEqual(report["transfer"]["passes"]["sta_pair_only"], 2)
        self.assertEqual(report["transfer"]["best_margin_fs"], -798102)

    def test_false_pass(self):
        self.first["contrasts"]["fir_draw"]["both_models_clear_25ps"] = True
        with self.assertRaises(ValueError):
            verify(self.doc, self.files)

    def test_gate(self):
        self.first["gates"]["add_search"]["false_pin_rejected"] = False
        with self.assertRaises(ValueError):
            verify(self.doc, self.files)

    def test_missing_corner(self):
        self.first["paths"].popitem()
        with self.assertRaises(ValueError):
            verify(self.doc, self.files)

    def test_changed_query(self):
        next(iter(self.first["paths"].values()))["commands_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            verify(self.doc, self.files)
