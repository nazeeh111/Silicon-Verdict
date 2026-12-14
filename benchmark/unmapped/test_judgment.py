"""Exercise the registered scorer on old data and exact arithmetic fixtures."""

import copy
import csv
import itertools
import json
import random
import unittest
from fractions import Fraction
from statistics import mean

import judgment as j
from judgment import r


class Layouts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = r.MIRROR / "records"
        cls.nom = json.loads((base / "prepare.json").read_bytes())["panel"]
        cls.fpga = json.loads((base / "fpga.json").read_bytes())
        cls.sides = {
            k: json.loads((base / (k + ".json")).read_bytes())["panel"]
            for k in ("left", "right")
        }
        for k, rows in cls.sides.items():
            nets = json.loads((base / ("nets-" + k + ".json")).read_bytes())["rows"]
            for row in rows:
                row[k]["connectivity"] = nets[row["task"] + "_" + row["method"]]

    def test_preserve_previous_fault(self):
        rejected = []
        with open(r.TRAINING, newline="") as f:
            ref = list(csv.DictReader(f))
        self.assertEqual(len(self.nom), 306)
        for i, b in enumerate(self.nom):
            row = j.describe(
                b,
                self.fpga[i]["row"],
                {side: panel[i] for side, panel in self.sides.items()},
            )
            self.assertEqual(
                (b["task"], b["method"]), (ref[i]["task"], ref[i]["method"])
            )
            if row["target"] is None:
                rejected.append((b["task"], b["method"]))
                self.assertIn("disconnected", row["right_issues"])
            elif ref[i]["task_status"] == "qualified_model":
                self.assertEqual(row["target"], int(ref[i]["target_fs"]))
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0][0], "k27x31")

    def test_separate_every_issue(self):
        raw = self.sides["left"][0]["left"]
        self.assertEqual(j.qualify(raw), [])
        for k in ("drc", "antenna"):
            self.assertIn(k, j.qualify({**raw, k: 1}))
        for k in ("different_pins", "disconnected", "sta_exceptions"):
            q = copy.deepcopy(raw)
            q["connectivity"][k] = ["fault"]
            self.assertIn(k, j.qualify(q))
        for c in j.VIEWS:
            for k, v, why in [
                ("missing_checks", True, "checks"),
                ("signal_annotation", False, "annotation"),
                ("limit_violations", 1, "electrical"),
            ]:
                q = copy.deepcopy(raw)
                q["views"][c][k] = v
                self.assertIn(c + "_" + why, j.qualify(q))
            for k in ("setup", "hold"):
                q = copy.deepcopy(raw)
                ref = q["views"][c]
                ref[k + "_slack_fs"][ref[k + "_path"][1]] = -1
                ref["hold_fs" if k == "hold" else "period_fs"] = (
                    -1 if k == "hold" else 20_000_001
                )
                self.assertIn(c + "_" + k, j.qualify(q))
        q = copy.deepcopy(raw)
        q["views"]["ff"]["setup_slack_fs"].pop()
        with self.assertRaisesRegex(ValueError, "endpoint"):
            j.qualify(q)
        out = j.describe(
            self.nom[0], self.fpga[0]["row"], {"right": self.sides["right"][0]}
        )
        self.assertIsNone(out["target"])
        self.assertEqual(out["left_issues"], ["missing"])


class Outcomes(unittest.TestCase):
    @staticmethod
    def row(name, learned, analytic, signed=80, other=100):
        costs = {m: 100 for m in j.METHODS}
        costs.update(learned=learned, analytic=analytic, signed=signed, direct=other)
        data = {
            m: {"target": v, **{f: 1 for f in j.FORECAST}} for m, v in costs.items()
        }
        pick = j.winners(data)
        return {"task": name, **j.single(data, pick)}

    def test_interval(self):
        records = [
            self.row("1", 90, 100),
            self.row("2", 120, 100),
            self.row("3", 90, 90),
        ]
        result = j.evaluate(records)
        self.assertEqual(result["complete"], 3)
        self.assertEqual(
            result["policies"]["signed"]["complete_cases"]["best_including_ties"], 3
        )
        d = result["learned_minus"]["analytic"]["complete_cases"]
        self.assertEqual((d["wins"], d["ties"], d["losses"]), (1, 1, 1))
        self.assertEqual(d["leave_one_out"], [-6.25, 12.5])
        self.assertAlmostEqual(d["mean"], 25 / 6)
        self.assertEqual(d["paired_percentile_95"], [-12.5, 25.0])
        self.assertEqual(
            result["policies"]["learned"]["complete_cases"]["max_regret_pct"], 50
        )

    def test_bootstrap_rank(self):
        x = [Fraction(i * i, 8) for i in range(8)]
        rng = random.Random(41007)
        v = sorted(
            sum(x[rng.randrange(8)] for k in range(8)) / 8 for draw in range(10000)
        )
        summary = j.summarize(x)
        self.assertEqual(summary["paired_percentile_95"], [v[249], v[9749]])
        # Rebuilding in a different order still resets the stream.
        j.summarize([5, 6])
        self.assertEqual(j.summarize(x)["mean"], mean(x))
        self.assertIsNone(j.summarize([10])["leave_one_out"])

    def test_no_false_tie(self):
        result = j.evaluate(
            [
                self.row("x", 90, 100),
                self.row("y", None, None),
                self.row("z", 100, 90, other=None),
            ]
        )
        ref = result["learned_minus"]["analytic"]
        self.assertEqual(result["complete"], 1)
        self.assertEqual(ref["ties_possible"], [0, 1])
        self.assertEqual(ref["wins_possible"], [1, 2])
        self.assertEqual(ref["losses_possible"], [1, 2])
        self.assertEqual(ref["observed_delta_fs"], {"x": -10, "z": 10})
        self.assertIsNone(ref["full_mean_pp"])
        self.assertEqual(result["policies"]["learned"]["mean_lower_bound_pct"], 12.5)
        self.assertIsNone(result["policies"]["learned"]["full_mean_regret_pct"])
        blank = j.evaluate([self.row("x", None, None)])
        self.assertIsNone(blank["learned_minus"]["analytic"]["complete_cases"])
        self.assertIsNone(blank["learned_minus"]["analytic"]["matched_mean_fs"])

    def test_reversal_counts(self):
        rows = {
            m: dict.fromkeys(j.FORECAST + j.READOUT, i)
            for i, m in enumerate(j.METHODS, 1)
        }
        for q in rows.values():
            q["right"] = -q["left"]
            q["depth"] = 2
        rows["signed"]["target"] = None
        table = j.reversals([rows])
        self.assertEqual(len(table), len(list(itertools.combinations(range(8), 2))))
        self.assertEqual(table["ticks_vs_right"]["reversed"], 36)
        self.assertEqual(table["depth_vs_right"]["first_tied"], 36)
        self.assertEqual(table["ticks_vs_target"]["missing"], 8)
        self.assertEqual(table["ticks_vs_depth"]["second_tied"], 36)
        self.assertEqual(j.pair(1, 1, 2, 2), "both_tied")
        self.assertEqual(j.winners(rows)["depth"], "direct")


if __name__ == "__main__":
    unittest.main()
