"""Control checks for separating retrospective engineering from the benchmark."""

import json
import unittest
from copy import deepcopy

from manufacturing.records import digest, formatted

from . import assess, followup, margin, seal


class Sensitivity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.readings = json.loads(seal.document(assess.TARGET))
        cls.patch = json.loads(followup.OUT.read_bytes())

    def test_no_label_changes(self):
        snapshot = digest(formatted(self.readings))
        result = followup.stress(self.readings, self.patch["antennas"])
        self.assertEqual(result, self.patch)
        self.assertEqual(snapshot, assess.ROUTES)
        self.assertEqual(snapshot, digest(formatted(self.readings)))
        self.assertTrue(result["retrospective"])
        self.assertEqual(result["flags_after"], 0)
        self.assertEqual(result["affected"], 20)
        self.assertEqual(len(result["tasks"]), 5)
        self.assertEqual(
            sum(
                not x["clean"]
                for t in self.readings.values()
                for item in t["results"].values()
                for x in item["layouts"].values()
            ),
            19,
        )
        for report in result["tasks"].values():
            self.assertEqual(report["original_minima"], report["repaired_minima"])

    def test_mixed_inputs(self):
        for key in ("scope", "missing", "changed"):
            doc = deepcopy(self.patch["antennas"])
            if key == "scope":
                doc["scope"] = "prior"
            elif key == "missing":
                del doc["tasks"]["cin-53"]
            else:
                sample = next(iter(doc["tasks"]["cin-69"]["reroutes"].values()))
                sample["before"]["area_nm2"] += 1
            with self.assertRaises(ValueError):
                followup.stress(self.readings, doc)

    def test_setup_identity(self):
        plain = (margin.eda.BASE / "route.tcl").read_text()
        insert = "repair_timing -setup -setup_margin 8.0\ndetailed_placement\nestimate_parasitics -placement\n"
        self.assertEqual(margin.script().replace(insert, ""), plain)
        self.assertEqual(margin.script().count(insert), 1)
        self.assertEqual(
            margin.program()["sha256"],
            self.readings[margin.TASK]["results"][margin.METHOD]["source"],
        )
