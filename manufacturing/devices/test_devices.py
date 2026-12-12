"""Negative controls on the real comparison outputs and archived binary."""

import unittest
from copy import deepcopy

from manufacturing.records import digest, formatted

from . import audit
from .drc import inventory
from .labels import without_device_text
from .schematic import TOP


class Devices(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.suite = audit.records("suite")
        cls.diagnostic = audit.records("flat")

    def setUp(self):
        self.inv = deepcopy(self.suite["sv1/inventory.json"])
        self.rep = deepcopy(self.suite["sv1/deep.json"])

    def test_accounting(self):
        v = audit.validate("sv1", self.inv, self.rep)
        self.assertEqual(
            (v["instances"], v["placed"], v["device_definitions"]), (4029, 33250, 290)
        )
        self.assertFalse(v["has_electrical_exception"])
        self.assertTrue(
            audit.validate(
                "phase_four",
                self.suite["phase_four/inventory.json"],
                self.suite["phase_four/deep.json"],
            )["has_electrical_exception"]
        )

    def test_unsupported_scope(self):
        for field in ("authorized", "physical"):
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(ValueError, "source"),
            ):
                audit.validate("sv1", self.inv, dict(self.rep, **{field: True}))
        with self.assertRaisesRegex(ValueError, "stream"):
            audit.validate("counter_two", self.inv, self.rep)

    def test_missing_zero_and_spurious_results(self):
        for kind in ("reference", "width", "flipflop"):
            for issue in ("absent", "empty", "wrong"):
                data = deepcopy(self.rep)
                row = data["results"][kind]
                if issue == "absent":
                    del data["results"][kind]
                elif issue == "empty":
                    row["layout_devices_before_simplification"] = 0
                else:
                    row["match"] = not row["match"]
                with (
                    self.subTest(kind=kind, issue=issue),
                    self.assertRaises(ValueError),
                ):
                    audit.validate("sv1", self.inv, data)

    def test_missing_subcircuit_with_coherent_totals(self):
        db = self.rep["results"]["reference"]["database"]
        for v in (db, db["circuits"][TOP]):
            v["pairs"]["subcircuit"]["Match"] -= 1
        with self.assertRaisesRegex(ValueError, "non-filler"):
            audit.validate("sv1", self.inv, self.rep)

    def test_counts_with_rehashed_inventory(self):
        self.inv["devices_with_multiplicity"]["sg13_lv_pmos"] += 1
        self.rep["inventory_sha256"] = digest(formatted(self.inv))
        with self.assertRaisesRegex(ValueError, "weighted"):
            audit.validate("sv1", self.inv, self.rep)

    def test_false_flat_pass(self):
        data = deepcopy(self.diagnostic)
        data["sv1/flat.json"]["results"]["reference"]["match"] = True
        with self.assertRaisesRegex(ValueError, "flat failure"):
            audit.flat(data)

    def test_changed_diagnostic(self):
        data = deepcopy(self.diagnostic)
        data["sv1/labels.json"]["removed_cell_text"] -= 1
        with self.assertRaisesRegex(ValueError, "label-only"):
            audit.flat(data)
        with self.assertRaisesRegex(ValueError, "invalid record"):
            without_device_text(b"\x00\x08\x0c\x00")

    def test_marker_inventory(self):
        header = b"<report-database><categories><category><name>M2.j</name><description>Minimum   coverage</description></category></categories><items>"
        row = b"<item><cell>reference</cell><category>'M2.j'</category><values><value>p</value></values></item>"
        end = b"</items></report-database>"
        twice = inventory(header + 2 * row + end)
        self.assertEqual(twice["markers"], 2)
        self.assertEqual(twice["violations"], {"M2.j": {"reference": 2}})
        self.assertEqual(twice["descriptions"]["M2.j"], "Minimum coverage")
        self.assertNotEqual(
            twice["marker_sha256"], inventory(header + row + end)["marker_sha256"]
        )
        with self.assertRaisesRegex(ValueError, "missing"):
            inventory(b"<report-database/>")


if __name__ == "__main__":
    unittest.main()
