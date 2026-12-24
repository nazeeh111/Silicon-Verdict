"""Tampering and coverage tests for the retained-bit transistor experiment."""

import json
import unittest
from copy import deepcopy

from . import evidence, monitor, retained


class ObservationControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.views = {(m, c): monitor.load(m, c) for m, c in evidence.VIEWS}

    def test_panel(self):
        data = [
            obs for rec in self.views.values() for obs in rec["observations"].values()
        ]
        self.assertEqual(len(data), 24)
        self.assertEqual(len({obs["input_sha256"] for obs in data}), 24)
        self.assertEqual(sum(obs["summary"]["rows"] for obs in data), 156352)
        self.assertEqual(sum(bool(obs["solver_messages"]) for obs in data), 11)
        self.assertEqual(
            {k for r in self.views.values() for k in r["observations"]},
            {
                tag
                for mode, corner in self.views
                for tag in retained.entries(mode, corner)
            },
        )

    def test_reject_changes(self):
        for change in (
            "missing",
            "timing",
            "bracket",
            "log",
            "diagnostic",
            "deck",
            "manifest",
            "mode",
            "raw",
            "approved",
            "extra",
        ):
            r = deepcopy(self.views["carryfliptile", "tt"])
            obs = r["observations"]
            tag = next(iter(obs))
            first = obs[tag]
            if change == "missing":
                del obs[tag]
            if change == "timing":
                first["summary"]["rows"] += 1
            if change == "bracket":
                # Shift a valid bracket outward by one fs. Crossing time stays the same.
                first["brackets_fs"]["31"][0][0] -= 1
            if change == "log":
                first["log_sha256"] = "a" * 64
            if change == "diagnostic":
                first["solver_messages"] = []
            if change == "deck":
                first["input_sha256"] = "b" * 64
            if change == "manifest":
                r["receipt"]["pin"]["run"] = "1"
            if change == "mode":
                r["mode"] = "carrytile"
            if change == "raw":
                first["printed_sha256"] = "b" * 64
            if change == "approved":
                r["approved"] = True
            if change == "extra":
                obs["bonus"] = first
            with self.subTest(change=change), self.assertRaises(ValueError):
                monitor.check(r, "carryfliptile", "tt")

    def test_unrelated_solver_log(self):
        item = self.views["carrytile", "ff"]
        observation = next(iter(item["observations"].values()))
        wrong = json.dumps({"log": monitor.simulator.pack("SV_TRANSIENT_COMPLETE\n")})
        with self.assertRaisesRegex(ValueError, "unverified solver log"):
            monitor.verify_startup(observation, wrong)


if __name__ == "__main__":
    unittest.main()
