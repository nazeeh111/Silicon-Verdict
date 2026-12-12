"""Decision controls on the archived original GDS and public engineering bundle."""

import json
import unittest
from copy import deepcopy

from manufacturing.devices.audit import records
from manufacturing.devices.review import attach, verify_package
from manufacturing.records import BASE, formatted

from .audit import audit, verify_drc, verify_result
from .compute import scope


class Density(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = audit()
        cls.rules = records("drc")
        cls.kit = {
            "review.json": formatted(
                {
                    "variant": "reference",
                    "approved_for_submission": False,
                    "physical_observations": 0,
                    "gds_sha256": scope("sv1"),
                }
            ),
            "original/tt_submission.zip": (BASE / "tt_submission.zip").read_bytes(),
            "README.md": b"# Verification example\n",
        }
        attach(cls.kit)

    def test_decision(self):
        result = self.data["sv1"]
        self.assertEqual(
            35 * result["height_nm"] * result["width_nm"] // 100 - result["upper_nm2"],
            45861195,
        )
        self.assertEqual(
            (
                sum(d["decision"] == "insufficient" for d in self.data.values()),
                len(self.data),
            ),
            (3, 12),
        )

    def test_tamper(self):
        for k, v in (
            ("physical", True),
            ("approved", True),
            ("upper_nm2", 22144341550),
            ("decision", "inconclusive"),
            ("width_nm", 202081),
            ("gds", scope("counter_two")),
        ):
            with self.subTest(key=k), self.assertRaises(ValueError):
                verify_result("sv1", {**self.data["sv1"], k: v})

    def test_drc(self):
        for k, v in (
            ("runner_exit", 0),
            ("markers_present", False),
            ("markers", 0),
            ("decision", "PASS"),
            ("violations", {}),
            ("category_instances", 578),
            ("authorized", True),
        ):
            with self.subTest(key=k), self.assertRaises(ValueError):
                verify_drc("sv1", {**self.rules["sv1.json"], k: v})

    def test_omitted_faults(self):
        verify_package(self.kit)
        self.assertFalse(any(k.endswith(".gds") for k in self.kit))
        for victim in (
            "bound.json",
            "deep.json",
            "drc.json",
            "port-check/sv1/flat.json",
        ):
            package = deepcopy(self.kit)
            package["checks/devices/" + victim] = b"{}"
            with (
                self.subTest(file=victim),
                self.assertRaisesRegex(ValueError, "altered device"),
            ):
                verify_package(package)

    def test_unsupported_clearance(self):
        meta = json.loads(self.kit["review.json"])
        meta["device_review"]["decision"] = "PASS"
        with self.assertRaisesRegex(ValueError, "altered device"):
            verify_package({**self.kit, "review.json": formatted(meta)})
        meta["variant"] = "dual"
        with self.assertRaisesRegex(ValueError, "not this reviewed"):
            verify_package({**self.kit, "review.json": formatted(meta)})
