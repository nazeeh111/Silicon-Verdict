"""Negative checks on original waveforms, qualified results and failed controls."""

import json
import unittest
from copy import deepcopy

from . import cone, decisions, integrity, propagation, signals


class Preflight(unittest.TestCase):
    def test_clocks(self):
        for name, launch in propagation.PREPARATIONS.items():
            pins, stop = cone.table(250, 1500, False, launch)
            clocks = [t for t, v in pins["clk"] if v]
            selected = [t for t, v in pins["uio_in[0]"]][1:]
            self.assertEqual(stop, launch + 5000)
            self.assertEqual(clocks[-2:], [launch, launch + 1500])
            self.assertEqual(
                [t - s for t, s in zip(clocks[1:4], selected, strict=True)],
                {
                    "original": [2500, 2250, 3500],
                    "extended": [2500, 2250, 8000],
                    "patient": [8000] * 3,
                }[name],
            )
        self.assertRaises(ValueError, cone.table, 250, 1500, False, 31000)

    def test_saved_preload(self):
        chart = json.loads(signals.OUT.read_bytes())
        states = signals.check(chart)
        self.assertEqual(states["original-ss-base"], [0, 0, 1, 0])
        self.assertEqual(states["extended-ss-base"], [0, 0, 1, 0])
        self.assertEqual(states["patient-ss-base"], [1, 1, 1, 1])
        lane = chart["rows"]["original-ss-base"]["lanes"]["11"]
        self.assertGreater(lane["lead_fs"], 100000)
        self.assertEqual(lane["stored"], 0)
        lane["stored"] = 1
        self.assertRaises(ValueError, signals.check, chart)

    def test_solver_tolerance_is_per_lane(self):
        rows = json.loads((integrity.HOME / "ss-load/assessment.json").read_bytes())[
            "conditions"
        ]
        group = {k.split("-")[-1]: r for k, r in rows.items()}
        self.assertTrue(propagation.compare(group)["qualified"])
        changed = deepcopy(group)
        # A common change in absolute delay leaves the two gaps untouched.
        for v in changed["fine"]["report"]["paths"].values():
            v["effective_fs"] += 6000
            v["data_fs"] += 6000
        self.assertFalse(propagation.compare(changed)["qualified"])
        changed["fine"]["report"]["skew_minus_binary_fs"][0] *= -1
        self.assertRaises(ValueError, propagation.compare, changed)

    def test_short_guard_and_qualification(self):
        r = integrity.Replay()
        bad = decisions.replay(r, "ss", False)
        self.assertEqual((bad["request_count"], bad["targets"]), (8, {"invalid": 32}))
        self.assertTrue(
            all(
                v["status"] == "bad_guard" and v["last_failure_ps"] is None
                for v in bad["verdict"]["lanes"].values()
            )
        )
        sample = json.loads((integrity.HOME / "ss/ss-boundaries.json").read_bytes())[
            "observations"
        ]["base-5000"]
        for field, value in (
            ("qualified", True),
            ("top_ok", False),
            ("initial_errors", []),
            ("window_ps", [0, 0]),
        ):
            self.assertRaises(
                ValueError,
                decisions.check_row,
                dict(sample, **{field: value}),
                cone.FIRST,
                5000,
            )
        sample["observed"]["10"]["target"] = "wrong"
        self.assertRaises(ValueError, decisions.check_row, sample, cone.FIRST, 5000)

    def test_changed_trace_or_claim(self):
        case = json.loads((integrity.HOME / "trial.json").read_bytes())
        self.assertRaises(ValueError, integrity.traces, dict(case, physical=True))
        self.assertRaises(
            ValueError,
            integrity.traces,
            dict(case, solver_messages=["unknown solver failure"]),
        )
        self.assertRaises(
            ValueError, integrity.traces, dict(case, rows=case["rows"] - 1)
        )
        self.assertRaises(
            ValueError, integrity.traces, case, case["columns"], "wrong deck"
        )
        case["trace"]["sha256"] = "0" * 64
        self.assertRaises(ValueError, integrity.traces, case)

    def test_incomplete_identity(self):
        self.assertEqual(integrity.Replay().partial()["completed"], 14)
        r = json.loads((integrity.HOME / "incomplete-panel.json").read_bytes())
        self.assertRaises(ValueError, integrity.archives.check, r, "transient-panel")
        r["manifest"]["conclusion"] = "success"
        self.assertRaises(ValueError, integrity.bind, r)
