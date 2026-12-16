"""Boundary, timing, preparation and exclusion checks without a circuit simulator."""

import unittest
from copy import deepcopy

from . import decision as z
from . import decks as d
from . import readout as r
from .readout import bits


class Rules(unittest.TestCase):
    def test_training(self):
        p = d.policy()
        self.assertEqual(p["commands_ps"], {"a": 1532, "b": 1567, "c": 1574, "d": 5000})
        self.assertEqual(d.request(1532499), 1532)
        self.assertEqual(d.request(1532500), 1533)
        if d.LOCK:
            self.assertEqual(len(d.read()["jobs"]), 32)
        self.assertEqual(
            p["bit"]["four"], [False, True, True, False, True, False, False, True]
        )
        self.assertEqual(
            p["bit"]["exchange4"], [True, False, False, True, False, True, True, False]
        )

    def test_order(self):
        self.assertEqual(
            z.order([7, 12], [13, 22]),
            {"status": "better", "gap_fs": 1, "opposing_radius_fs": 0.5},
        )
        self.assertEqual(z.order([7, 12], [12, 22])["status"], "overlap")
        self.assertEqual(z.order([8, 12], [4, 7])["status"], "worse")
        self.assertEqual(z.result(["worse", "overlap"]), "contradicted")
        self.assertEqual(z.result(["better", "better"]), "supported")
        self.assertEqual(z.result(["overlap", "better"]), "unresolved")
        self.assertEqual(z.result(["missing", "worse"]), "withheld")

    def test_ambiguity(self):
        row = {"mode": "four", "a": 88, "preload": 131, "mask": 15}
        state = bits.oracle(row, 2)
        self.assertEqual(bits.fields(state)["bytes"], [131] * 8)
        self.assertEqual(bits.fields(bits.oracle(row, 1))["bytes"], [3] * 8)
        self.assertTrue(bits.wrong(bits.oracle(row, 0), state, True))
        point = {
            "terminal": {
                "status": "pair",
                "period_fs": 1532000,
                "highs_fs": [600000, 610000],
                "low_fs": 932000,
            },
            "veto": {},
            "valid": True,
            "settled": state,
        }
        xs = {k: deepcopy(point) for k in d.SETTINGS}
        self.assertTrue(r.combine(xs, row)["all_correct"])
        xs["fine"]["terminal"]["highs_fs"][0] += 10000
        self.assertTrue(r.combine(xs, row)["valid"])
        xs["fine"]["settled"][48] ^= 1
        mixed = r.combine(xs, row)
        self.assertIsNone(mixed["pass"]["bytes"][0])
        self.assertTrue(mixed["pass"]["bit"][0])
        self.assertFalse(mixed["all_correct"])
        xs["fine"]["terminal"]["highs_fs"][0] += 1
        self.assertFalse(r.combine(xs, row)["valid"])
        xs["fine"]["terminal"] = {"status": "not_idle"}
        self.assertIsNone(r.combine(xs, row)["pass"])

    def test_guard_and_reversal(self):
        forecast = d.policy()
        mask = forecast["bit"]["four"]
        cases = {
            k: {
                "valid": True,
                "all_correct": k == "d",
                "periods_fs": [d.TARGET + n, d.TARGET + n + 5],
                "unknown": [],
                "readback": {"bytes": forecast["direct"]["four"]},
                "pass": {"bit": mask, "bytes": mask},
            }
            for k, n in zip("abcd", [30000, 6200, 200, 3468000], strict=True)
        }

        def answer():
            return z.score(cases, "four", "original", forecast)

        self.assertEqual(answer()["decision"], "better")
        self.assertEqual(answer()["cases"]["c"]["loss_fs"], 0)
        cases["b"]["periods_fs"] = [d.TARGET, d.TARGET]
        self.assertEqual(answer()["decision"], "worse")
        cases["d"]["all_correct"] = False
        self.assertEqual(answer()["decision"], "missing")
        cases["b"]["valid"] = False
        self.assertEqual(answer()["exclusions"], ["b", "d"])
