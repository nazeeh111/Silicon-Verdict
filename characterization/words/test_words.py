"""Examples selected before the first simulation, including missing and tied cases."""

import unittest
from copy import deepcopy

from . import evaluate as e
from . import experiment, prior


def values(binary=28, skew=28):
    return {str(k): [binary if k in (10, 13) else skew] * 2 for k in prior.LANES}


def sample(binary=28, skew=28):
    return e.observation(values(binary, skew))


def make(values):
    return {
        k: {
            "decision": {"qualified": True, "wrong": [], "ambiguous": []},
            "clock_errors": [],
            "sensitivity": {"checked": 496, "stable": True},
            "rows": 500,
            "bytes": deepcopy(values),
            "checkpoints": {
                "states": {str(i): [1, 0, 1, 1] for i in range(124)},
                "terminal": {
                    "status": "pair",
                    "period_fs": 2000000,
                    "highs_fs": [980000, 990000],
                    "low_fs": 1020000,
                },
            },
        }
        for k in experiment.MODES
    }


class Contract(unittest.TestCase):
    def setUp(self):
        self.grid = {k: sample() for k in experiment.CASES}

    def test_late(self):
        self.grid.update(a=sample(28, 30), b=sample(28, 12))
        r = e.compare("tt", self.grid)
        self.assertEqual(r["decision"], "no_first_witness")
        self.assertEqual(r["witness_ps"]["binary"], [1700])

    def test_uncertainty(self):
        self.grid.update(a=sample(12, 12), b=sample(28, 12), c=sample(28, 12))
        r = e.compare("tt", self.grid)
        self.assertEqual(r["decision"], "binary")
        self.assertEqual(r["first_ps"], {"binary": 1700, "skew": 1975})
        self.assertEqual(r["delta_ps"], [125, 400])
        self.assertEqual(r["residual_ps"], 75)
        self.assertTrue(r["robust"])
        self.grid["c"] = sample()
        self.assertFalse(e.compare("tt", self.grid)["robust"])

    def test_disputed_read(self):
        y = values()
        y["11"] = [12, 12]
        self.grid["a"] = e.point(make(y))["score"]
        self.assertEqual(e.compare("tt", self.grid)["decision"], "binary")
        y["11"] = [12, 28]
        self.grid["a"] = e.point(make(y))["score"]
        self.assertEqual(e.compare("tt", self.grid)["decision"], "withheld")

    def test_veto(self):
        x = make(values())
        x["refined"]["checkpoints"]["terminal"]["period_fs"] += 10000
        self.assertFalse(e.point(x)["flags"])
        x["refined"]["checkpoints"]["terminal"]["period_fs"] += 1
        self.assertEqual(e.point(x)["flags"], ["shift_over_10_ps"])
        for field, item in [
            ("clock_errors", ["early"]),
            ("bytes", values(12, 28)),
            ("sensitivity", {"stable": False}),
            ("decision", {"qualified": False, "wrong": [], "ambiguous": []}),
        ]:
            x = make(values())
            x["refined"][field] = item
            self.assertIsNone(e.point(x)["score"])

    def test_missing_or_opposite(self):
        self.assertEqual(e.compare("ff", self.grid)["decision"], "tie")
        self.grid["a"] = sample(12, 28)
        r = e.compare("ff", self.grid)
        self.assertEqual(r["decision"], "skew")
        self.assertEqual(r["regret_ps"], [0, 0])
        self.grid["c"] = sample(28, 12)
        r = e.compare("tt", self.grid)
        self.assertEqual(r["decision"], "nonmonotone")
        self.assertIsNone(r["thresholds_ps"])
        del self.grid["c"]
        self.assertEqual(e.compare("tt", self.grid)["missing"], ["c"])

    def test_schedule(self):
        experiment.prior_controls()
        for i, t in enumerate(experiment.LEVELS["tt"]):
            for c, pct in (("ff", 66), ("ss", 159)):
                self.assertEqual((t * pct + 250) // 500 * 5, experiment.LEVELS[c][i])
        if experiment.LOCK is not None:
            self.assertEqual(42, len(experiment.locked()))
