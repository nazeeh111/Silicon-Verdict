"""Check the fixed outcomes and force ambiguous, corrupted and partial records."""

import json
import unittest

from asic.accumulator.study import unpack

from . import chains as c
from . import score as s


class Forecast(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = s.read()
        cls.cost = cls.book["layouts"]["four"]["static"]["tt"]
        cls.data = json.loads((c.ROOT / "four/four.json").read_bytes())

    def test_forecast(self):
        for mode, r in self.book["layouts"].items():
            self.assertEqual(
                (r["draw_n"], r["draw_eligible"], r["draw_support"]), (32, 0, 0)
            )
            for k, x in r["static"].items():
                self.assertEqual(
                    x["winners"], ["signed" if mode == "four" else "binary"]
                )
                self.assertEqual(x["predicted_win"], mode == "exchange4")
                self.assertFalse(x["isolated_win"])
                self.assertTrue(x["clear"])
                self.assertEqual(
                    self.book["exchanges"][k]["changed"],
                    ["binary-skew", "direct-binary", "signed-binary"],
                )
                self.assertEqual(
                    len(self.book["exchanges"][k]["survive_25ps"]),
                    3 if k == "ss" else 2,
                )
                self.assertEqual(x["local"]["signed"]["confirmed"], mode == "four")
                self.assertEqual(x["local"]["binary"]["confirmed"], mode == "exchange4")
        self.assertEqual(self.cost["regret_fs"]["binary"], 391855)
        self.assertEqual(self.cost["regret_fs"]["skew"], 362171)

    def test_bit_transfer(self):
        x, y = (self.book["layouts"][k] for k in c.PAIRS)
        self.assertFalse(x["directed_transfer"] or y["directed_transfer"])
        for k in s.CORNERS:
            left, right = x["directed"][k], y["directed"][k]
            self.assertEqual(left["omitted"], {"13": "unsupported"})
            self.assertFalse(left["complete"] or left["cleared"])
            self.assertTrue(right["opposite"] and right["all_eight"])
            self.assertFalse(right["cleared"])
            self.assertTrue(all(p["control_fs"] < 0 for p in right["pairs"]))
        self.assertEqual(sum(d["reconstruction"]["paths"] for d in (x, y)), 2817)

    def test_ties_and_span(self):
        base = {k: 500000 for k in c.LANES}
        costs = s.rank("four", base, 100000)
        self.assertFalse(costs["predicted_win"] or costs["clear"])
        self.assertEqual(len(s.crosscheck(costs, self.cost)["includes_tie"]), 6)
        # Gap and clearance are both strict. Check 50 ps equality in each.
        a = {10: 400000, 13: 400000, 11: 450000, 12: 450000}
        self.assertFalse(s.paired("four", a, "binary", "skew", 300000)["cleared"])
        a[11] += 1
        a[12] += 1
        self.assertFalse(s.paired("four", a, "binary", "skew", 350000)["cleared"])
        self.assertTrue(s.paired("four", a, "binary", "skew", 349999)["cleared"])
        del a[11]
        self.assertFalse(s.paired("four", a, "binary", "skew", 349999)["confirmed"])
        with self.assertRaisesRegex(ValueError, "incomplete"):
            s.rank("four", a, 100000)

    def test_corrupt_timing(self):
        from decimal import Decimal

        raw = unpack(self.data["responses"])
        for kind in ["max", "min"]:
            report = raw["held"]["tt"]["held_" + kind + ".json"]
            check = json.loads(report, parse_float=Decimal)["checks"][0]
            s.arithmetic(check, kind)
            for key in (
                "crpr",
                "margin",
                "data_arrival_time",
                "required_time",
                "slack",
            ):
                with self.subTest(key=key, kind=kind), self.assertRaises(ValueError):
                    s.arithmetic({**check, key: check[key] + Decimal("1e-13")}, kind)
            check["target_clock_path"][-1]["pin"] = "_wrong_/CLK"
            with self.assertRaisesRegex(ValueError, "wrong clock"):
                s.arithmetic(check, kind)

    def test_missing_bus_control(self):
        graph = c.read("four")
        data = self.data
        s.proof_and_gates(data, graph)
        for delta in [{"bus_reads": 0}, {"mutations": {}}, {"device_tested": True}]:
            with self.assertRaisesRegex(ValueError, "logic control"):
                s.proof_and_gates({**data, "gates": {**data["gates"], **delta}}, graph)


if __name__ == "__main__":
    unittest.main()
