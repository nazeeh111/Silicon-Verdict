"""Use the pinned E inputs, with all damaged copies confined to memory."""

import io
import json
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from manufacturing.records import formatted

from .. import directional, process_check, project
from . import audit


class Holds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = audit.audit()
        cls.mode, cls.other = project.MODES[:2]
        _, cls.doc, cls.selection = process_check.read(cls.mode)

    def test_originals_and_diagnostics(self):
        self.assertTrue(self.report["archive_checks_passed"], self.report)
        self.assertEqual(self.report["decision"], "HOLD")
        self.assertEqual(set(self.report["layouts"]), set(project.MODES))
        hashes = set()
        for row in self.report["layouts"].values():
            self.assertEqual(row["decision"], "HOLD")
            self.assertEqual(set(row["missing"]), set(audit.MISSING))
            evidence = row["evidence"]
            self.assertFalse(evidence["power"]["integrated_supply_verified"])
            self.assertEqual(evidence["power"]["schematic_ports"], ["VGND", "VPWR"])
            self.assertNotEqual(evidence["build_pdk"], evidence["isolated_deck_pdk"])
            hashes.add(evidence["drawing_control_gds_sha256"])
            for key, markers in (("issued", 4), ("detached_fill", 0)):
                stream = evidence[key]
                hashes.add(stream["gds_sha256"])
                self.assertEqual(stream["isolated_markers"], markers)
                self.assertEqual("spef_sha256" in stream, key == "issued")
                self.assertTrue(
                    all(
                        (v < 0) == bool(markers)
                        for v in stream["density_margin_nm2"].values()
                    )
                )
        self.assertEqual(len(hashes), 12)
        first = self.report["layouts"][self.mode]["evidence"]
        self.assertEqual(first["issued"]["density_margin_nm2"]["M2.j"], -5911015065)
        self.assertEqual(first["detached_fill"]["density_margin_nm2"]["M2.j"], 80213460)

    def test_metal_area_and_rule_identity(self):
        layouts = deepcopy(self.doc["layouts"])
        sel = deepcopy(self.selection)
        sel["copy"]["layers"]["TM1"]["total_nm2"] = 7829589599  # 1 nm² short
        with self.assertRaisesRegex(ValueError, "filler density"):
            audit.density(sel, layouts)
        drc = layouts["bare"]["drc"]
        drc["violations"]["M5.j"] = drc["violations"].pop("M4.j")
        with self.assertRaisesRegex(ValueError, "bare density"):
            audit.density(self.selection, layouts)

    def test_lvs_mismatch_behind_log_verdict(self):
        layout = deepcopy(self.doc["layouts"]["bare"])
        db = layout["devices"]["width"]["database"]
        # A width fault can leave the top cell matched. Check subcircuits too.
        self.assertEqual(db["circuits"][audit.TOP]["status"], "Match")
        db["pairs"]["circuit"].pop("NoMatch")
        with self.assertRaisesRegex(ValueError, "width"):
            audit.devices(layout)
        layout["inventory"]["ports"].pop(0)
        with self.assertRaisesRegex(ValueError, "powered schematic"):
            audit.devices(layout)

    def test_swapped_spef_isolated_to_one_row(self):
        path = directional.HOME / "inputs"
        target = path / (self.mode + ".spef.xz")
        other = (path / (self.other + ".spef.xz")).read_bytes()
        read = Path.read_bytes
        with patch.object(
            Path, "read_bytes", lambda p: other if p == target else read(p)
        ):
            report = audit.audit()
        self.assertFalse(report["archive_checks_passed"])
        row = report["layouts"][self.mode]
        self.assertEqual(row["decision"], "HOLD")
        self.assertIn("different design", row["error"])
        self.assertNotIn("evidence", row)
        self.assertEqual(
            report["layouts"][self.other], self.report["layouts"][self.other]
        )

    def test_added_release_claim_outside_pinned_manifest(self):
        target = project.HERE / "records" / "process" / self.mode / "receipt.json"
        receipt = json.loads(target.read_bytes())
        receipt["approved_for_submission"] = True
        read = Path.read_bytes
        with (
            patch.object(
                Path,
                "read_bytes",
                lambda p: formatted(receipt) if p == target else read(p),
            ),
            self.assertRaisesRegex(ValueError, "unsupported process receipt"),
        ):
            audit.inspect(self.mode)

    def test_missing_registry_holds_all(self):
        read = Path.read_bytes
        with patch.object(
            Path,
            "read_bytes",
            lambda p: b"{}" if p == project.HERE / "pins.json" else read(p),
        ):
            report = audit.audit()
        self.assertFalse(report["archive_checks_passed"])
        for row in report["layouts"].values():
            self.assertIn("registry", row["error"])
            self.assertEqual(row["decision"], "HOLD")

    def test_saved_report_substitution(self):
        def verify(saved):
            with (
                patch.object(audit, "audit", return_value=deepcopy(self.report)),
                patch("sys.argv", ["audit", "--verify-stdin"]),
                patch("sys.stdin", buffer=io.BytesIO(formatted(saved))),
                patch("sys.stdout", buffer=io.BytesIO()),
            ):
                return audit.main()

        self.assertEqual(verify(self.report), 0)
        for key, value in (
            ("decision", "RELEASE"),
            ("approved_for_submission", True),
            ("physical", True),
            ("power_verified", True),
        ):
            self.assertEqual(verify({**self.report, key: value}), 1)
        saved = deepcopy(self.report)
        evidence = saved["layouts"][self.mode]["evidence"]
        evidence["issued"].update(evidence["detached_fill"])
        self.assertEqual(verify(saved), 1)


if __name__ == "__main__":
    unittest.main()
