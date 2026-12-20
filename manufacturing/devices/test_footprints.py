"""Check the handoff that precedes the full IHP rule deck."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from manufacturing.records import REV, digest

from . import drc


class Footprint(unittest.TestCase):
    def setUp(self):
        self.home = Path(__file__).resolve().parents[2]
        self.table = {
            "1x1": (
                "area",
                "area1",
                "area2",
                "area3",
                "clock35",
                "delay",
                "four",
                "exchange4",
                "offset",
                "carrytile",
                "carryfliptile",
                "carryrace",
                "carryfliprace",
                "carrybase",
                "carryflipbase",
            ),
            "1x2": (
                "two",
                "base",
                "exchange",
                "mask",
                "mixed",
                "swapped",
                "fourwide",
                "exchange4wide",
                "carryspan",
                "carryflipspan",
                "offsetwide",
                "offsetswapwide",
            ),
            "2x2": (
                "maskwide",
                "carrysquare",
                "carryflipsquare",
                "carryseven",
                "carryflipseven",
                "carryspace",
                "carryflipspace",
                "carryjoint",
                "carryflipjoint",
                "carryjoint60",
                "carryflipjoint60",
            ),
        }

    def check(self, body, expect, label=None, data=b"example"):
        name = "accumulator_" + (label or body["stage"])
        with patch.object(Path, "mkdir"), patch.object(drc, "run_deck") as runner:
            if expect:
                drc.record(name, None, False, delivered=(body, data))
                runner.assert_called_once_with(
                    name, None, drc.OUT / name, body["run"], data
                )
            else:
                with self.assertRaises(ValueError):
                    drc.record(name, None, False, delivered=(body, data))
                runner.assert_not_called()

    def test_inventory(self):
        self.assertEqual(
            drc.FOOTPRINTS,
            {mode: k for k, stages in self.table.items() for mode in stages},
        )
        for tile, stages in [*self.table.items(), (None, ["unknown"])]:
            for stage in stages:
                for value in (*self.table, "2x1"):
                    body = {
                        "stage": stage,
                        "tiles": value,
                        "physical": False,
                        "approved_for_submission": False,
                        "gds_sha256": digest(b"example"),
                        "process": {"PDK_VERSION": REV},
                        "run": "fixture",
                    }
                    self.check(body, value == tile)

    def test_repeated_carry(self):
        from asic.carryline.devices import JOINT, TILES, record

        for mode in (*JOINT, *TILES):
            doc, _ = record(mode)
            with self.subTest(mode=mode):
                with patch.object(drc, "digest", return_value=doc["gds_sha256"]):
                    self.check(doc, True)
                    self.check({**doc, "tiles": "1x2"}, False)
                self.check(doc, False)

    def test_matched_reports(self):
        for mode in ("base", "exchange", "mixed", "swapped", "four", "exchange4"):
            if mode in ("base", "exchange"):
                group = "deployment"
            elif mode in ("four", "exchange4"):
                group = "fourway"
            else:
                group = "mixed"
            home = self.home / "asic" / group / "records/launch"
            body = json.loads((home / (mode + "-report.json")).read_bytes())
            self.assertEqual(body["tiles"], drc.FOOTPRINTS[mode])
            with patch.object(drc, "digest", return_value=body["gds_sha256"]):
                self.check(body, True)
                self.check(body, False, "two")
                wrong_tiles = "1x2" if body["tiles"] == "1x1" else "1x1"
                for k, v in [
                    ("physical", True),
                    ("approved_for_submission", True),
                    ("tiles", wrong_tiles),
                    ("process", {"PDK_VERSION": "mismatch"}),
                ]:
                    self.check({**body, k: v}, False)
            self.check(body, False)
