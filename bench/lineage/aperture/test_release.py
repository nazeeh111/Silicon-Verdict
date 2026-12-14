"""Mutate registered receipts and check the real split without treating it as hardware."""

import json
import unittest

from . import prime
from . import records as r


class Published(unittest.TestCase):
    def test_records_must_remain_distinct(self):
        for stage, expected in ((r.STAGE, 9), (prime.STAGE, 15)):
            root = r.regime(stage)[0]
            data = (root / "index.json").read_bytes()
            rows = r.registered(stage, data)
            self.assertEqual(len(rows), expected)
            with self.assertRaises(ValueError):
                r.registered(r.STAGE if stage == prime.STAGE else prime.STAGE, data)
            rows.pop("ss/fine")
            with self.assertRaises(ValueError):
                r.registered(stage, r.formatted(rows))

    def test_observed_outcomes(self):
        bad = json.loads((r.ROOT / "outcomes.json").read_bytes())
        self.assertFalse(bad["complete"])
        self.assertEqual(bad["eligible"], 0)
        self.assertIsNone(bad["scores"])
        for row in bad["observations"].values():
            for case in row.values():
                self.assertEqual(case["strict"]["bad_clocks"], 122)
                self.assertEqual(len(case["faults"]), 123)
        good = json.loads((r.regime(prime.STAGE)[0] / "outcomes.json").read_bytes())
        self.assertFalse(good["physical"] or good["submitted"])
        self.assertEqual(good["decision"], "HOLD")
        self.assertEqual(good["eligible"], 6)
        self.assertEqual(good["strict"]["scores"], good["scores"])
        self.assertEqual(good["strict"]["eligible"], 6)
        self.assertEqual(good["cases"]["conventional/ff"]["bits"], [0, 1, 1, 1])
        for model, cells, bits in (
            ("guarded", 3, 19),
            ("arrival", 4, 22),
            ("all_new", 2, 17),
        ):
            self.assertEqual(
                good["scores"][model], {"cells_of_6": cells, "bits_of_24": bits}
            )
        for entry in good["observations"].values():
            for case in entry.values():
                self.assertTrue(case["strict"]["input"]["valid"])
        # Invalidate a single classified bit. The five other cells keep credit.
        doc = good["observations"]
        doc["ff/fine"]["graph"]["bits"][2] ^= 1
        report = r.evaluate(doc, json.loads(r.predict.BASE.read_bytes()), True)
        self.assertEqual(report["eligible"], 5)
        self.assertEqual(
            report["scores"]["arrival"], {"cells_of_6": 3, "bits_of_24": 18}
        )
