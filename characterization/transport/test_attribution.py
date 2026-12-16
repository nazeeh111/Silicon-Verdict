"""Counterexamples found while inspecting the original readout and reversal margin."""

import unittest

from characterization.carrier import composite

from . import eligibility as e
from . import verify


def bank():
    def waves(offset):
        source = [1500, 14900, 28300, 41700, 43232]
        return {
            "rises_fs": [(t + offset) * 1000 for t in source],
            "falls_fs": [(t + offset + 700) * 1000 for t in source],
            "ordered": True,
        }

    return {
        "pad": waves(0),
        "clk": waves(1300),
        **{str(k): waves(1540) for k in range(124)},
    }


class Audit(unittest.TestCase):
    def test_local(self):
        x = bank()
        self.assertEqual(e.ownership(x, 49732000)["errors"], [])
        # Register 123 could remain unchanged even if it missed launch.
        x["123"]["rises_fs"][-2:] = [44600000, 45400000]
        x["123"]["falls_fs"][-2:] = [45300000, 46100000]
        self.assertEqual(composite.correlate({"nets": x}), [])
        self.assertIn("local-123-3", e.ownership(x, 49732000)["errors"])

    def test_delayed_receiver(self):
        x = bank()
        for name in list(x):
            if name == "pad":
                continue
            for edge in e.DIRECTIONS:
                x[name][edge][-1] += 766000
        self.assertIn("pad_rises_fs", e.ownership(x, 49732000)["errors"])

    def test_isolation(self):
        vals = {k: 0.24 for k in e.CHANNELS}
        self.assertTrue(e.isolation(vals))
        vals["idle_half"] = 0.24048
        self.assertEqual(round(1000 * vals["idle_half"] / 1.2), 200)
        self.assertFalse(e.isolation(vals))
        self.assertEqual(
            e.idle(
                [[0, 0.008, -0.24048], [1, 0.24, 0.12]], ["idle_project", "idle_half"]
            ),
            vals,
        )

    def test_fractional_margin(self):
        for x, y, expected in (
            ([7, 12], [13, 22], 1),
            ([7, 12], [12, 22], 0),
            ([8, 12], [4, 7], -1),
        ):
            self.assertEqual(
                e.envelope(x, y),
                {"signed_gap_fs": expected, "opposing_radius_fs": abs(expected) / 2},
            )

    def test_bounds(self):
        item = {
            "status": "pair",
            "period_fs": 1532000,
            "rises_fs": [43000000, 44532000],
            "falls_fs": [43700000, 45232000],
            "highs_fs": [700000, 700000],
            "low_fs": 832000,
        }
        e.aligned(item)
        e.aligned({**item, "period_fs": 1532001})
        for k, v in (
            ("period_fs", 1532002),
            ("low_fs", 832007),
            ("highs_fs", [700002, 700000]),
        ):
            with self.assertRaisesRegex(ValueError, "interval"):
                e.aligned({**item, k: v})

    def test_require_raw(self):
        with self.assertRaisesRegex(ValueError, "raw"):
            verify.verify(record=True)
