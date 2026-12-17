"""Try altered deck inputs, changed outcomes, substituted archives and unsafe claims."""

import json
import unittest
from copy import deepcopy

from characterization.shuttle27 import check_process as report
from characterization.shuttle27 import process, technology
from scripts import archive_run


class Technology(unittest.TestCase):
    def test_input_binding(self):
        inputs = technology.check()
        old, new = inputs["revisions"]
        self.assertNotEqual(old, new)
        inputs["revisions"].reverse()
        with self.assertRaisesRegex(ValueError, "different inputs"):
            technology.check(inputs)
        inputs = technology.check()
        folders = inputs["folders"]
        self.assertEqual(len(folders[technology.KIT]["delta"]), 23)
        for kit in technology.BOTH:
            for check in ("drc", "lvs"):
                self.assertEqual(
                    folders[kit + "/libs.tech/klayout/tech/" + check]["delta"], {}
                )
        self.assertEqual(
            technology.delta({"x": ["120000", "a"]}, {"x": ["100644", "a"]}),
            {"x": [["120000", "a"], ["100644", "a"]]},
        )

    def test_only_named_artifact(self):
        name = "audit-process-carrier27-" + report.SOURCE
        self.assertTrue(archive_run.audit_name(name, report.SOURCE))
        self.assertFalse(
            archive_run.audit_name(name.replace("27-", "28-"), report.SOURCE)
        )
        self.assertFalse(archive_run.audit_name(name, "f" * 40))
        self.assertEqual(
            {report.PREFIX + x for x in report.FILES}, archive_run.CARRIER27_FILES
        )


class Receipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.header, _, _, cls.previous = process.inputs("four")
        cls.record = json.loads((report.HERE / "four/comparison.json").read_bytes())

    def reject(self, fields, value):
        row = deepcopy(self.record)
        part = row
        for field in fields[:-1]:
            part = part[field]
        part[fields[-1]] = value
        with self.assertRaises(ValueError):
            report.compare("four", row, self.previous, self.header)

    def test_controls(self):
        result = report.compare("four", self.record, self.previous, self.header)
        self.assertEqual(result["layout"]["bare"]["markers"], 4)
        for k in ("bare", "filler"):
            for name in ("reference", "flipflop", "width"):
                self.reject(
                    ["layouts", k, "devices", name, "match"], name != "reference"
                )
        self.reject(["layouts", "bare", "drc", "markers"], 0)
        self.reject(["networks", "drawing", "gds"], self.header["streams"]["bare"])
        self.reject(["networks", "bare", "signs"], {})
        self.reject(["comparison", "network", "bare", "different_fields"], [])

    def test_no_integration_or_approval(self):
        for k in ("physical", "integrated", "approved"):
            self.reject([k], True)
        self.reject(["decision"], "PASS")
        self.reject(["checked_pdk"], self.header["source_pdk"])
        self.reject(["design"], "exchange4")

    def test_duplicates(self):
        records = json.loads((report.HERE / "process.json").read_bytes())["layouts"]
        current = {m: records[m] for m in process.LAYOUTS}
        self.assertEqual(report.summary(current)["lvs_controls_correct"], 12)
        with self.assertRaisesRegex(ValueError, "duplicated"):
            report.summary({"four": current["four"], "exchange4": current["four"]})


if __name__ == "__main__":
    unittest.main()
