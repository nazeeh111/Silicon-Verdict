"""Test missing evidence, strict order, bias and the independent readback export."""

import csv
import io
import json
import unittest

from . import analysis as a
from . import verify as v


class Boundaries(unittest.TestCase):
    def test_ordinal(self):
        self.assertFalse(a.both([True, False]))
        self.assertIsNone(a.both([False, None]))
        for values, status in [
            ([True, True, True, True], "left_censored"),
            ([True, False, False, True], "nonmonotonic"),
            ([False, True, None, True], "unresolved"),
            ([False, True, True, False], "guard_failed"),
        ]:
            x = a.bracket(values)
            self.assertEqual(x["status"], status)
            self.assertIsNone(x["bounds_ps"])
            self.assertIsNone(a.compare(x, x)["delta_ps"])
        x, y, z = (a.bracket([False] * i + [True] * (4 - i)) for i in (1, 2, 3))
        self.assertEqual(a.compare(x, y)["order"], "overlap")
        self.assertEqual(a.compare(x, z), {"order": "first", "delta_ps": [250, 3750]})
        self.assertEqual(
            a.compare(z, x), {"order": "second", "delta_ps": [-3750, -250]}
        )

    def test_rails(self):
        for x in [-100000, 200000, 800000, 1100000]:
            self.assertEqual(v.decide([x] * 3), "boundary")
        for x in [-100001, 200001, 799999, 1100001]:
            self.assertIsNone(v.decide([x] * 3))
        self.assertEqual(v.decide([800001, 910000, 1099999]), 1)
        self.assertEqual(v.decide([-99999, 0, 199999]), 0)
        self.assertIsNone(v.decide([0, 0, 1000000]))

    def test_wide_control(self):
        series = json.loads(v.INDEX.read_bytes())
        x = series["four"]
        self.assertIsNone(a.capture(x, "original", "a")["bytes"][0])
        self.assertIsNone(a.capture(x, "full", "c")["bytes"][0])
        self.assertIsNotNone(a.capture(x, "full", "c")["bit"][0])
        self.assertFalse(a.capture(x, "original", "a")["qualified"])
        x["short-d"]["all_correct"] = False
        for level in "abcd":
            z = a.capture(x, "short", level)
            self.assertFalse(z["qualified"])
            self.assertEqual(z["bytes"], [None] * 8)
            self.assertEqual(z["bit"], [None] * 8)
        self.assertIsNone(a.energy(x)["relative"]["all"])
        x["idle-d"]["all_correct"] = False
        self.assertEqual(set(a.energy(x)["relative"].values()), {None})

    def test_summary_from_csv(self):
        result, data = a.calculate(json.loads(v.INDEX.read_bytes()))
        self.assertEqual(data, a.SHEET.read_bytes())
        self.assertEqual(result, json.loads(a.OUT.read_bytes()))
        rows = list(csv.DictReader(io.StringIO(data.decode())))
        self.assertEqual(
            len({(r["mode"], r["level"], r["case"], r["lane"]) for r in rows}), 192
        )
        primary = [r for r in rows if int(r["period_ps"]) == 1532]
        self.assertEqual(len(primary), 48)
        passes = []
        for r in primary:
            expected = int(r["preload"])
            for _ in range(2):
                expected = (int(r["a"]) * 21 + 25 * expected) % 256
            self.assertEqual(expected, int(r["expected"]))
            observed = int(r["observed"])
            self.assertEqual(r["byte_correct"], str(observed == expected))
            bit = (observed ^ expected) & 8 == 0
            self.assertEqual(r["bit3_correct"], str(bit))
            self.assertEqual(bit, r["method"] in ("signed", "binary"))
            if observed == expected:
                passes.append(r["method"])
        self.assertEqual(sorted(passes), ["binary"] * 12 + ["signed"] * 3)
        self.assertEqual(sum(r["qualified"] == "False" for r in rows), 16)
        self.assertEqual(sum(not r["byte_correct"] for r in rows), 18)
        self.assertEqual(sum(not r["bit3_correct"] for r in rows), 16)
