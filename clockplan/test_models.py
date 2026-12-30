"""Regression against routed models and an unfamiliar panel with four copies."""

import csv
import io
import unittest
from dataclasses import replace
from fractions import Fraction

from . import examples, sheets
from .records import Grid, Protocol, fs, parse


class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.adder = examples.encode(examples.adder())
        cls.strict = Protocol(Grid(), reversal=True)

    def test_adder_all_inputs(self):
        for k, n, q, tol in [
            (1, 1, Fraction(1, 8388608), 56332),
            (2, 2, Fraction(1, 128), 26802),
            (3, 6, Fraction(3, 256), 26802),
            (None, 29, Fraction(649263995613609984, 2**65), 26033),
        ]:
            with self.subTest(cap=k):
                s, rows, pins = sheets.generate(self.adder, self.strict, k)
                self.assertEqual(s["cases"], 268)
                self.assertEqual(s["total_weight"], 1 << 65)
                self.assertEqual(Fraction(s["fraction"]), q)
                self.assertEqual(s["last_delivery_fs"], tol)
                self.assertEqual(len(s["full_cover_lower_bound"]), 19)
                self.assertEqual((s["covered_cases"], s["blocked_cases"]), (n, 239))
                self.assertEqual(len(rows), 536)
                self.assertEqual(len(pins), 10 * n)
                self.assertEqual(s["unknown_hold_rows"], 0)
                for pin in pins:
                    req, est = fs(pin[4]), fs(pin[7])
                    if pin[-2] == "late":
                        self.assertLess(req + tol, est - 25000)
                    else:
                        self.assertGreaterEqual(req - tol, est + 25000)
                    if pin[9] is not None:
                        self.assertEqual(
                            ((int(pin[10], 16) ^ int(pin[12], 16)) >> pin[9]) & 1, 1
                        )

    def test_adder_at_the_next_fs(self):
        p = replace(self.strict, delivery=26803)
        summary = sheets.generate(self.adder, p, 3)[0]
        self.assertEqual(summary["fraction"], "1/128")
        ablated = sheets.generate(self.adder, replace(self.strict, common=True), 3)[0]
        self.assertLess(ablated["covered_weight"], (3 << 65) // 256)

    def test_feedback_every_copy_and_corner(self):
        p = Protocol(Grid(), setup_only=True)
        for pair, n, limit, minimum in [
            ("signed", 48, 53296, 3),
            ("binary", 224, 40105, 5),
        ]:
            data = examples.encode(examples.feedback(pair))
            self.assertEqual(len(parse(data)), 818)
            summary, rows, pins = sheets.generate(data, p, 3)
            self.assertEqual(
                (summary["covered_cases"], summary["last_delivery_fs"]), (n, limit)
            )
            self.assertEqual(len(summary["full_cover_lower_bound"]), minimum)
            self.assertEqual(summary["unknown_hold_rows"], 818 * 30)
            self.assertEqual(len(rows), 818 * 6)
            self.assertEqual(len(pins), n * 30)
            self.assertEqual(sum(a[-2] == "late" for a in pins), n * 12)
            requests = {}
            for row in pins:
                self.assertEqual(requests.setdefault((row[0], row[3]), row[4]), row[4])
            self.assertEqual(len(requests), 3 * n)
            if pair == "binary":
                for cap, earned, size in [(2, 0, 0), (4, 224, 3), (5, 256, 5)]:
                    result = sheets.generate(data, p, cap)[0]
                    self.assertEqual(
                        (result["covered_weight"], len(result["requests_fs"])),
                        (earned, size),
                    )

    def test_interleaving_and_hold(self):
        # A 127-bit result, lanes with different target positions and a sparse menu.
        base = "case,run,lane,method,setup_ps,bit,held,before,after,hold_ps,clock\n"
        table = io.StringIO()
        table.write(base)
        writer = csv.writer(table)
        for run in ("cool", "hot"):
            for slot, model, delay, bit in [
                ("A0", "FirA", 830, 1),
                ("A1", "FirA", 850, 126),
                ("B0", "FirB", 1000, 1),
                ("B1", "FirB", 1020, 3),
            ]:
                writer.writerow(
                    (
                        "foo",
                        run,
                        slot,
                        model,
                        delay,
                        bit,
                        0,
                        0,
                        hex(10 + 2**126),
                        0,
                        "group",
                    )
                )
            writer.writerow(
                ("foo", run, "tap", "control", 880, "", "", "", "", 11, "group")
            )
        p = Protocol(Grid.explicit([918000, 939125, 970000]))
        data = table.getvalue().encode()
        self.assertEqual(sheets.generate(data, p)[0]["requests_fs"], [939125])
        for old, new in [
            (b"850,", b"1000,"),
            (b"850,", b"1001,"),
            (b"880,", b"950,"),
            (b"11,group", b"-,group"),
        ]:
            if new.startswith(b"-"):
                with self.assertRaises(ValueError):
                    sheets.generate(data.replace(old, new, 1), p)
            else:
                self.assertFalse(
                    sheets.generate(data.replace(old, new, 1), p)[0]["requests_fs"]
                )
        missing = data.replace(b",0,group", b",,group", 1)
        self.assertFalse(sheets.generate(missing, p)[0]["covered_cases"])
        self.assertTrue(
            sheets.generate(missing, replace(p, setup_only=True))[0]["covered_cases"]
        )
