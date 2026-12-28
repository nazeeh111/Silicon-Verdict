"""Try the actual registered deliveries, including several wrong-source controls."""

import json
import tempfile
import unittest
from pathlib import Path

from manufacturing.records import digest

from . import delivery as d
from . import export, inventory, stage, wires


class Deliveries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.name = "carrytile-f8"
        cls.folder = d.BASE / cls.name
        cls.blob = (cls.folder / "delivery.tar.xz").read_bytes()
        cls.files = d.recover(cls.blob)
        cls.report = json.loads((cls.folder / "delivery.json").read_bytes())

    def test_all_inputs_from_locked_source(self):
        inventory.verify()
        for name in stage.MODES:
            doc = (d.BASE / name / "delivery.json").read_bytes()
            data = json.loads(doc)
            with self.subTest(name=name):
                self.assertEqual(
                    data["run_data"]["sha"], "e6c1069bb6f2680db10296b8e1aed13950b11c5b"
                )
                self.assertEqual(data["run_data"]["freeze"], d.FREEZE)
                self.assertEqual(len(data["files"]), 33)
                self.assertEqual(len(data["prechecks"]), 10)
                self.assertGreater(data["hold_slack_ns"], 0)
                self.assertGreater(data["setup_slack_ns"], 0)
                self.assertEqual(len(data["locations"]["state_origins_nm"]), 142)
                self.assertEqual(len(data["locations"]["calibration_origins_nm"]), 143)

    def test_rename_applies_to_unprotected_registers_only(self):
        raw = self.files[d.NET]
        original = d.proof.stage.TOP
        self.assertIn(original.encode(), raw)
        renamed = wires.logical(raw, 8)
        self.assertNotEqual(renamed, raw)
        self.assertEqual(wires.logical(raw, 32), raw)
        self.assertEqual(wires.logical(raw, 0), raw)
        self.assertEqual(wires.logical(renamed, 8), renamed)
        self.assertEqual(digest(raw), self.report["files"][d.NET])
        with self.assertRaises(ValueError):
            wires.logical(raw.replace(b"decoded0[8]", b"decoded0[1]"), 8)
        with self.assertRaises(ValueError):
            wires.logical(raw.replace(b"decoded0[8]", b"q0[8]"), 8)

    def test_negative_receipts(self):
        for key in (d.SDC, d.NET, d.GDS, d.SPEF, d.DEF, d.LVS, "precheck/results.xml"):
            bad = {**self.files, key: self.files[key] + b" "}
            with (
                self.subTest(key=key),
                self.assertRaisesRegex(ValueError, "selected bytes"),
            ):
                inventory.match(self.name, self.report, self.blob, bad)
        wrong = {
            **self.report,
            "run_data": {
                **self.report["run_data"],
                "run": inventory.RUNS["carryfliptile-f8"],
            },
        }
        with self.assertRaisesRegex(ValueError, "different job"):
            inventory.match(self.name, wrong, self.blob, self.files)
        with self.assertRaises(ValueError):
            d.audit_sources("carryfliptile-f8", self.files)

    def test_export_readback_and_existing_data(self):
        with tempfile.TemporaryDirectory(prefix="sv-kit-") as tmp:
            base = Path(tmp).resolve()
            output = base / self.name
            count, gds = export.issue(self.name, output)
            self.assertEqual(gds, self.report["gds_sha256"])
            with self.assertRaises(FileExistsError):
                export.issue(self.name, output)
            entries = (output / "SHA256SUMS").read_text().splitlines()
            self.assertEqual(count, len(entries) + 1)
            for line in entries:
                want, filename = line.split("  ")
                self.assertEqual(digest((output / filename).read_bytes()), want)
            self.assertEqual(
                (output / "tt_submission" / (d.TOP + ".nom.spef")).read_bytes(),
                self.files[d.SPEF],
            )
            self.assertIn("HOLD", (output / "HOLD.md").read_text())


if __name__ == "__main__":
    unittest.main()
