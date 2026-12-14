"""Check all published tasks and the boundary between repeated and held-out inputs."""

import unittest
from collections import Counter
from fractions import Fraction as F

from asic.deployment import panel, shared, targets
from manufacturing.comparison import CORNERS

from . import fit, forecast, inputs, obtain


class Numerical(unittest.TestCase):
    def test_solver(self):
        self.assertEqual(fit.solve([[3, 1, 3], [1, 2, 5]]), [F(1, 5), F(12, 5)])
        self.assertRaisesRegex(ValueError, "pivot", fit.solve, [[3, 9, 3], [9, 27, 1]])

    def test_units(self):
        t = {
            "period_ps": [1100, 1300],
            "logic_stages": 15,
            "wire_ps": [6, 10],
            "setup_ps": [50, 100],
            "capture_minus_launch_ps": [-20, -10],
        }
        self.assertEqual(
            fit.features(t), (1, F(6, 5), 2, F(3, 2), F(4, 5), F(3, 4), F(-3, 2))
        )
        p = fit.estimates(t, [F(-5), 0, 0, 0, 0, 0, F(2)])
        self.assertEqual(
            p,
            {
                "interval": (1100000, 1300000),
                "low": (1125000, 1125000),
                "midpoint": (1200000, 1200000),
                "high": (1275000, 1275000),
                "corrected": (1192000, 1192000),
            },
        )

    def test_orientation(self):
        row = [(210000, 250000), (220000, 240000), (300001, 310000), (310000, 320000)]
        for winner, values in ((0, row), (1, row[2:] + row[:2])):
            r = fit.margins([values] * 6, [150000] * 6)
            self.assertEqual(
                (r["winner"], r["score"], r["headroom"]), (winner, 50001, 60000)
            )
            self.assertEqual(
                fit.margins([values] * 6, [150000] * 5 + [160000])["score"], 50000
            )
        # A controller ceiling can make both choices indistinguishable.
        tie = fit.margins([row[2:] + row[:2]] * 6, [400000] * 6)
        self.assertEqual((tie["score"], tie["winner"]), (-190000, 0))

    def test_malformed_inputs(self):
        self.assertRaisesRegex(
            ValueError,
            "incomplete",
            obtain.examine,
            {},
            "base",
            "ff",
            {},
            {"u": 1},
            {"u": 1},
        )
        self.assertRaisesRegex(ValueError, "inventory", self.assert_input)
        self.assertRaisesRegex(ValueError, "SDF", fit.bounds, {"period_ps": [999, 200]})

    @staticmethod
    def assert_input():
        from .pilot import reconstruct

        reconstruct("entry,assignment\n", shared.check(), {})


class Actual(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.x = inputs.read()
        cls.f = forecast.read()
        cls.prior = shared.check()

    def test_population(self):
        y = self.f["summary"]
        self.assertEqual(y["scripts"], 15054)
        self.assertEqual(len(self.x["paths"]["base"]), 2462)
        self.assertEqual(len(self.x["paths"]["exchange"]), 2556)
        self.assertEqual(set(self.x["tasks"]), set(self.f["rows"]))
        strata = Counter(r["set"] for r in self.f["rows"].values())
        self.assertEqual(strata, {"pilot": 56, "shared": 573, "new": 3636})
        seen = set()
        words = set()
        links = self.f["scripts"]
        for row in targets.selected(self.prior).values():
            words.add(row["word"])
            for side in panel.SIDES:
                for c in CORNERS:
                    for path in row["paths"][side]:
                        query = inputs.replay.command(path, c)
                        seen.add((side, inputs.digest(query.encode())))
        self.assertEqual((len(seen), len(words)), (600, 27))
        for k, trial in self.f["rows"].items():
            task = self.x["tasks"][k]
            calls = {
                (s, links[s][c][key])
                for s in panel.SIDES
                for key in task["paths"][s]
                for c in CORNERS
            }
            self.assertEqual(len(calls), 24)
            self.assertEqual(trial["pilot_matches"], len(calls & seen))
            expected = (
                "pilot"
                if task["word"] in words
                else "shared"
                if calls & seen
                else "new"
            )
            self.assertEqual(trial["set"], expected)
            self.assertEqual(k, inputs.name(trial["arm"], trial["bit"], trial["word"]))
            self.assertLessEqual(trial["estimates"]["interval"]["score"], 50000)

    def test_selection(self):
        for group, arms in self.f["summary"]["groups"].items():
            for arm, summary in arms.items():
                rows = {
                    k: r
                    for k, r in self.f["rows"].items()
                    if r["arm"] == arm and r["set"] == group
                }
                self.assertEqual(len(rows), summary["n"])
                self.assertEqual(
                    len({r["group"] for r in rows.values()}), summary["classes"]
                )
                self.assertEqual(set(summary["shortlists"]), set(forecast.POLICIES))
                for method, winners in summary["shortlists"].items():
                    ranks = []
                    for k, r in rows.items():
                        if method == "draw":
                            rank = shared.priority(arm, r["bit"], r["word"])
                        else:
                            q = r["estimates"][method]
                            m = [min(x, q["headroom"]) for x in q["leads"]]
                            self.assertEqual(
                                [q["score"], q["winner"]], [max(m), m.index(max(m))]
                            )
                            rank = (-max(m), q["winner"], r["bit"], r["word"])
                        ranks.append((rank, k))
                    self.assertEqual(winners, [k for _, k in sorted(ranks)[:8]])
