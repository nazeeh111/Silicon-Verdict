"""Mutate the original Linux responses to check the independent reader."""

import copy
import json
import unittest

from . import read_pins as pins


class Reader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mode = "carrytile"
        root = pins.ROOT
        cls.selection = pins.read(root / "packets/selection.json", pins.LOCK)
        cls.case = pins.read(
            root / "packets/carrytile.json", cls.selection["descriptions"][cls.mode]
        )
        cls.banks = pins.archive(cls.mode)("carrytile-banks")
        cls.sample = {
            c: pins.read(
                root / "timing/carrytile" / ("carrytile-" + c + ".rpt.gz"),
                cls.case["timing"][c],
            )
            for c in pins.CORNERS
        }
        cls.info = json.loads((root / "carrytile.json").read_bytes())
        cls.entry = pins.archive(cls.mode)("carrytile-ff-support")["signs"]["rise"]

    def run_panel(self, case, banks):
        return pins.replies(
            case,
            banks,
            self.sample,
            self.selection["groups"][self.mode],
            pins.Counter(),
        )

    def test_bad_bytes(self):
        for site in ("chip", "ordinal", "carry", "late", "read"):
            case = copy.deepcopy(self.case)
            banks = copy.deepcopy(self.banks)
            op = case["transactions"][0]
            if site == "chip":
                banks["replies"]["routed"][0][1] = "ef" * 19
            if site == "ordinal":
                op["index"] += 1
            if site == "carry":
                op["bytes"] = op["bytes"][:-26] + "01" + op["bytes"][-24:]
            if site == "late":
                op["edges"] += 1
            if site == "read":
                case["read"][8] = 8
            with self.subTest(site=site), self.assertRaises(ValueError):
                self.run_panel(case, banks)

    def test_endpoint_masks(self):
        panel = self.run_panel(self.case, self.banks)["rise"][0]
        for site in ("count", "edge", "coverage", "overflow", "pins"):
            d = copy.deepcopy(self.entry)
            if site == "count":
                d["support"]["rows"][0]["paired"][1] = "0"
            if site == "edge":
                d["timing"]["rows"][0]["end"] ^= 1
            if site == "coverage":
                d["probes"][1][0] = "0"
            if site == "overflow":
                d["probes"][3][1] = "1" + "0" * 80
            if site == "pins":
                d["probes"].pop()
            with self.subTest(site=site), self.assertRaises(ValueError):
                pins.inspect_pins(
                    (self.mode, "ff"),
                    self.info,
                    self.sample["ff"],
                    "rise",
                    d,
                    panel,
                    pins.Counter(),
                    {k: pins.Counter() for k in pins.POLICIES},
                    [],
                )

    def test_tap_pairs(self):
        for site in ("tap", "time", "identity", "narrow"):
            d = copy.deepcopy(self.entry)
            row = d["timing"]["taps"][1]
            if site == "time":
                row["step_fs"] += 1
            if site == "identity":
                row["stage"] += 1
            if site == "tap":
                row["separate_ps"][0] += 1
            if site == "narrow":
                row["shared_ps"][0] = row["separate_ps"][0] - 1
            with self.subTest(site=site), self.assertRaises(ValueError):
                pins.intervals(self.info, self.sample["ff"], "rise", d)

    def test_current_reports(self):
        data = pins.analyze()
        self.assertEqual(
            (pins.ROOT / "pins/findings.json").read_bytes(), pins.encoded(data)
        )
        self.assertEqual(data["metrics"]["endpoints"], 2304)
        self.assertEqual(len(data["exceptions"]), 48)
