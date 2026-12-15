"""Recorded reports are inputs to the test, not synthetic examples."""

import json
import unittest
from copy import deepcopy
from decimal import Decimal

from . import textlimits as lmt
from . import transfer as t


class PairedReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.samples = json.loads(t.SAMPLES.read_bytes())
        cls.record = json.loads(t.OUTPUT.read_bytes())

    def read(self, tag, src):
        v, kind = tag.split("/")
        return lmt.measured(
            src["text"], src["report"], src["desc"], kind, 4 if v == "image" else 9
        )

    def test_greatest_shifts(self):
        self.assertEqual(t.digest(t.SAMPLES.read_bytes()), t.SAMPLE_HASH)
        for tag, src in self.samples.items():
            v, kind = tag.split("/")
            item = self.record["changes"]["nominal"][kind]
            self.assertEqual(src["key"], item["first_worst"])
            self.assertEqual(self.read(tag, src), item[v + "_fs"])

    def test_text(self):
        tag = "image/max"
        valid = self.samples[tag]
        for src, dst in [
            ("0.201157987", "0.200157987"),
            ("^ _2408_/Y", "v _2408_/Y"),
            ("_3721_/CLK", "_3721_/D"),
            ("clock uncertainty", "missing"),
            ("20.000000000   20.000000000", "21.000000000   20.000000000"),
            ("-0.239685729", "-0.239885729"),
            ("-2.157540321", "-2.007540321"),
            ("17.823810577", "17.813810577"),
            ("slack (MET)", "slack (VIOLATED)"),
        ]:
            self.assertIn(src, valid["text"])
            malformed = {**valid, "text": valid["text"].replace(src, dst)}
            with self.subTest(src=src), self.assertRaises(ValueError):
                self.read(tag, malformed)

    def test_json(self):
        tag = "instrumented/min"
        for field in ("edge", "slew_pin", "clock", "slack", "missing", "net"):
            example = deepcopy(self.samples[tag])
            table = json.loads(example["report"])
            row = table["checks"][0]
            if field == "edge":
                row["source_path"][0]["sv_transition"] = "^"
            elif field == "slew_pin":
                row["source_path"][1]["arrival"] += 1e-10
            elif field == "clock":
                row["target_clock_path"][-1]["pin"] = "clk"
            elif field == "slack":
                row["slack"] += 1e-10
            elif field == "net":
                row["source_path"][-1]["net"] = "other"
            else:
                table["checks"].clear()
            example["report"] = json.dumps(table)
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.read(tag, example)

    def test_rounding(self):
        self.assertTrue(lmt.compatible(10, 0, 4))
        self.assertFalse(lmt.compatible(11, 0, 4))
        self.assertFalse(lmt.compatible(1000, Decimal("-1.00000000e-12"), 9))
        with self.assertRaises(ValueError):
            lmt.compatible(0, False, 9)

    def test_fixed(self):
        self.assertEqual(t.digest(t.OUTPUT.read_bytes()), t.HASH)
        results = self.record["decisions"]
        self.assertEqual(
            [results[k]["success_of_6"] for k in ("image", "instrumented", "common")],
            [4, 6, 4],
        )
        common = results["common"]
        self.assertEqual(
            [common["eligible_of_24"][s] for s in t.KEYS], [2, 1, 0, 0, 0, 0]
        )
        low = common["fixed"]["stored/ff"]
        self.assertEqual(low["lower_fs"] - low["upper_fs"], 14227)
        self.assertEqual(low["margin_twice_fs"], -19062)
        self.assertFalse(low["eligible"])
        high = common["fixed"]["stored/tt"]
        self.assertTrue(high["eligible"])
        self.assertFalse(high["pass"])
        self.assertEqual(high["margin_twice_fs"], -1554)
        self.assertEqual(high["width_fs"], 11865)

    def test_pin(self):
        records, meta = t.archives.read(
            t.paired.STAGE, t.NAMES, prefix=t.PREFIX, root=t.ROOT
        )
        records["image/execution.json"]["warnings"]["nominal"]["x"] = "new diagnostic"
        with self.assertRaises(ValueError):
            t.check(records, meta)

    def test_strict_common(self):
        # Individually open, but they touch at one point only.
        c = t.CORNERS
        hold = dict.fromkeys(c, 200000)
        floor = dict.fromkeys(c, 300000)

        def table(a, b):
            return {key: [[a, a], [a, a], [b, b], [b, b], [a, a]] for key in c}

        left, right = table(400000, 550000), table(500000, 650000)
        cases = [left, right]
        info = t.inventory.compare(cases, floor, hold, "direct")
        views = [t.inventory.compare([i], floor, hold, "direct") for i in cases]
        edge = t.intervals.edges(left, {"x": right}, floor, hold, "direct")
        t.verify_intersection(info, views, edge)
        self.assertFalse(info["0"]["uncertainty"]["25"]["passes"])
        self.assertTrue(info["0"]["uncertainty"]["0"]["passes"])
        info["0"]["uncertainty"]["25"]["passes"] = True
        with self.assertRaises(ValueError):
            t.verify_intersection(info, views, edge)


if __name__ == "__main__":
    unittest.main()
