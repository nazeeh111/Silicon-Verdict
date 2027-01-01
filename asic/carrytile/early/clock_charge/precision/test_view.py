"""Tamper controls for wire decisions. No browser or network required."""

import json
import unittest
from copy import deepcopy
from fractions import Fraction as F

from .. import audit
from . import check_view as reader
from . import cli, replay


class ExportChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = reader.reference()

    def test_critical_steps(self):
        intervals = self.data[0][cli.CASES["direct112"]]
        for size, stage in zip(("small", "extra"), intervals, strict=True):
            for side in (False, True):
                s = replay.fixed(stage.best, side).rstrip("0").rstrip(".")
                expected = reader.expected(self.data, "direct112", size, None, s)
                self.assertEqual(expected["strict_sign"], F(s) < stage.best)
                self.assertEqual(
                    reader.verify(self.data, json.dumps(expected)), expected
                )

    def test_loss_and_recovery(self):
        missing = "clknet_5_24__leaf_clk"
        fixed = reader.expected(self.data, "neural108", "loss", missing, "0.01")
        reserve = reader.expected(self.data, "neural108", "reserve", missing, "0.01")
        self.assertFalse(fixed["strict_sign"])
        self.assertTrue(reserve["strict_sign"])
        self.assertEqual(
            reserve["reference_set"],
            ["clknet_0_clk", "clknet_5_21__leaf_clk", "clknet_5_8__leaf_clk"],
        )
        self.assertEqual(sum(r["strict_sign"] for r in reserve["single_losses"]), 5)
        self.assertEqual(len(fixed["single_losses"]), 4)
        blob = json.dumps(reserve)
        expected = reader.verify(self.data, blob)
        self.assertEqual(expected, reserve)
        with self.assertRaises(ValueError):
            reader.verify(self.data, '{"case":"other",' + blob[1:])
        for field, bad in [
            ("physical", 0),
            ("measurements", False),
            ("decision", "GO"),
            ("csv_sha256", "stale"),
            ("def_sha256", None),
            ("contrast", "initial"),
            ("pool", reserve["pool"][:-1]),
            ("limit_ff", reserve["limit_ff"][::-1]),
            ("strict_sign", 1),
            ("extra", 1),
            ("view", "loss"),
            ("missing", None),
            ("error_ff", 0.01),
            ("error_ff", "0.010"),
            ("error_ff", "0.0100000000001"),
            ("error_ff", "NaN"),
            ("error_ff", "-0.01"),
            ("error_ff", "0.5"),
            ("case", "constructor"),
            ("reference_set", []),
        ]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                reader.verify(self.data, json.dumps(reserve | {field: bad}))
        bad = deepcopy(reserve)
        bad["single_losses"][1]["strict_sign"] = False
        with self.assertRaises(ValueError):
            reader.verify(self.data, json.dumps(bad))

    def test_impossible_inputs(self):
        for case, mode, missing in [
            ("direct112", "reserve", "clk"),
            ("neural108", "extra", "clk"),
            ("direct112", "loss", "not-a-wire"),
            ("neural112", "combined", None),
        ]:
            with self.assertRaises(ValueError):
                reader.expected(self.data, case, mode, missing, "0")
        for name in audit.LAYOUTS:
            self.assertEqual(len(self.data[1][name]), 64)
