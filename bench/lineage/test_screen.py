"""Offline controls for the routed and software-only practice records."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from . import audit, physical, screen
from .reader import read


class Screening(unittest.TestCase):
    def test_evidence(self):
        audit.verify()
        physical.audit()
        result = read(physical.RESULT)
        self.assertEqual(
            {s["eligible_for_device_fit"] for s in result.values()}, {False}
        )
        all_banks = [
            bank for s in result.values() for bank in s["diagnostics"]["held"]["banks"]
        ]
        self.assertEqual(
            [b["worst_gap_fs"] for b in all_banks], [-965490, -557511, -15444, -296005]
        )
        self.assertEqual(
            [len(b["screens"][1]["blocked"]) for b in all_banks], [6, 5, 1, 3]
        )

    def test_actual_reports(self):
        for role, m in physical.TRIALS.items():
            original = read(m.PUBLIC)
            for change in (
                "self",
                "omit",
                "pin",
                "margin",
                "veto",
                "claim",
                "period",
                "sign",
            ):
                data = deepcopy(original)
                t = data["timing"]["tt"]["held"]
                if change == "self":
                    t["limiting"] = "capture_12"
                elif change == "omit":
                    del t["paths_ps"]["capture_07"]
                elif change == "pin":
                    t["worst_pins"]["capture_14"]["max"][1] = "A/CLK"
                elif change == "margin":
                    t["control_ps"] += 0.001
                elif change == "veto":
                    t["possible_veto"] = []
                elif change == "claim":
                    data["physical"] = True
                elif change == "period":
                    t["paths_ps"]["capture_03"]["min"] = 0
                else:
                    t["comparisons"]["10/11"]["challenger_minus_direct_ps"][1] *= -1
                with (
                    self.subTest(role=role, change=change),
                    self.assertRaises(ValueError),
                ):
                    screen.outline(data)

    def test_strict_boundary(self):
        data = read(physical.calibration.PUBLIC)

        def paths(_):
            return {
                i: (1050000 if i == 2 else 1100001 if i == 7 else 1200000)
                for i in range(2, 14)
            }, 1000000

        with patch.object(screen, "signs", paths):
            bank = screen.one_view(data, "held")["banks"][0]
        self.assertTrue(bank["screens"][0]["complete"])
        self.assertEqual(bank["screens"][1]["blocked"], [2])
        self.assertIsNone(bank["screens"][1]["comparisons"]["graph"]["winner"])

    def test_no_unqualified_reversal(self):
        data = read(physical.RESULT)["later"]
        other = dict(data, gds_sha256="f" * 64, vehicle_sha256="a" * 64)
        cases = screen.paired(data, other)
        self.assertEqual(len(cases), 6)
        self.assertTrue(all(x["complete_bank_change"] == 0 for x in cases))
        self.assertTrue(
            all(
                y["reversal"] is (None if y["binary"] is None else False)
                for x in cases
                for y in x["contrasts"].values()
            )
        )
        with self.assertRaises(ValueError):
            screen.paired(data, data)


if __name__ == "__main__":
    unittest.main()
