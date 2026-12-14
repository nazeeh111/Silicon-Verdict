"""Grid and interruption controls with synthetic states and a published trace."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from . import journal, sampling


class Checkpoints(unittest.TestCase):
    def test_enclosing(self):
        vals = [[0, 0.19], [1, 0.35]]
        width, margin, levels, observed, _ = sampling.bracket(0, 0, [-3, 5], vals, 1, 1)
        self.assertEqual((width, levels), (8, [0, None, None]))
        self.assertAlmostEqual(observed[1], 0.25)
        self.assertLess(margin, 0)
        self.assertEqual(sampling.bracket(-3, 0, [-3, 5], vals, 1, 1)[2], [0, 0, 0])
        with self.assertRaises(ValueError):
            sampling.bracket(-4, 0, [-3, 5], vals, 1, 1)
        with self.assertRaises(ValueError):
            sampling.bracket(1, 0, [-20, 5], vals, 1, 1)

    def test_visibility(self):
        complete = {
            "checked": 144,
            "unavailable": 0,
            "qualified": True,
            "stable": True,
            "max_span_fs": 8000,
            "min_room_ppm": 41000,
            "interpolation_changes": 0,
            "neighbor_changes": 0,
        }
        ambiguous = dict(complete, stable=False, neighbor_changes=1)
        failed = dict(ambiguous, qualified=False)
        result = sampling.combine(
            {"observed": complete, "unclear": ambiguous, "failed": failed}
        )
        self.assertEqual(result["blocked"], ["unclear"])
        self.assertEqual(result["checked"], 432)
        self.assertEqual(result["neighbor_changes"], 2)

    def test_interrupt(self):
        with tempfile.TemporaryDirectory() as f:
            path = Path(f) / "reports"
            tracker = journal.Journal("ff", ["slow", "coarse"], path, adaptive=True)
            with tracker.call("slow"):
                (path / "slow.json").write_bytes(b"{}")
            tracker.schedule(["mid", "tighter"])
            with self.assertRaises(subprocess.TimeoutExpired), tracker.call("coarse"):
                raise subprocess.TimeoutExpired("no-program", 1)
            tracker.transition("mid", "pending", "running")
            journal.publish(path)
            receipt = json.loads((path / "partial-ff.json").read_bytes())
            inv = receipt["inventory"]
            self.assertEqual(inv["decision"], "withheld")
            self.assertEqual(inv["later_adaptive_requests"], "unknown")
            self.assertEqual(
                {k: v["disposition"] for k, v in inv["calls"].items()},
                {
                    "slow": "retained_without_panel_score",
                    "coarse": "solver_timeout",
                    "mid": "interrupted_or_unknown",
                    "tighter": "never_started",
                },
            )
            with self.assertRaises(ValueError):
                tracker.complete()
            (path / "slow.json").write_bytes(b"[]")
            with self.assertRaisesRegex(ValueError, "partial trace identity"):
                journal.publish(path)

    def test_failed_check_keeps_wave(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "reports"
            tracker = journal.Journal("tt", ["guard", "early"], folder)
            with self.assertRaises(ValueError), tracker.call("guard"):
                (folder / "guard.json").write_bytes(b"record")
                raise ValueError("solver diagnostic")
            item = journal.interrupted(tracker.data)["calls"]["guard"]
            self.assertEqual(item["disposition"], "solver_diagnostic")
            self.assertIn("sha256", item)
            with (
                self.assertRaisesRegex(ValueError, "no retained trial"),
                tracker.call("early"),
            ):
                pass
            self.assertEqual(tracker.data["calls"]["early"]["state"], "failed")
