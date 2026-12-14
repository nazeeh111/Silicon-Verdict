"""Adversarial decisions and a complete simulated scoring run without reading a new route."""

import csv
import io
import unittest
from fractions import Fraction as Q

import score


class TestScoring(unittest.TestCase):
    def test_qualification(self):
        import json
        from copy import deepcopy

        sample = json.loads((score.p.SV4 / "records/physical.json").read_bytes())[
            "panel"
        ][0]["routes"]["left"]

        def flags(entry):
            return {
                "primary_eligible": int(entry["eligible"]),
                "fully_qualified": int(score.predict.qualifying(entry)),
            }

        self.assertEqual(score.qualification([flags(sample)]), "qualified_model")
        antenna = deepcopy(sample)
        antenna["antenna"] = 1
        self.assertEqual(
            score.qualification([flags(sample), flags(antenna)]),
            "diagnostic_failed_additional",
        )
        fail = deepcopy(sample)
        fail["views"]["tt"]["setup_slack_fs"][0] = -1
        fail["views"]["tt"]["period_fs"] = 20000001
        fail["eligible"] = False
        self.assertEqual(
            score.qualification([flags(antenna), flags(fail)]),
            "diagnostic_failed_primary",
        )
        with self.assertRaises(ValueError):
            score.qualification([{"primary_eligible": 0, "fully_qualified": 1}])

    def test_disagreements(self):
        import json
        from itertools import combinations, product

        every = [{"x": x, "y": y} for x, y in product([-1, 0, 1], repeat=2)]
        levels = score.direction_counts(every, "x", "y")
        self.assertEqual(
            (levels["reversed"], levels["sign_disagreements"], levels["tie_both"]),
            (2, 6, 1),
        )
        frozen = json.loads((score.DATA / "before-left.json").read_bytes())
        pairs = [
            {k: a[k] - b[k] for k in ("ticks", "depth")}
            for rows in frozen["features"].values()
            for a, b in combinations(rows.values(), 2)
        ]
        self.assertEqual(
            score.direction_counts(pairs, "ticks", "depth"),
            {
                "pairs": 765,
                "strict": 519,
                "tie": 246,
                "reversed": 60,
                "tie_first_only": 114,
                "tie_second_only": 89,
                "tie_both": 43,
                "sign_disagreements": 263,
            },
        )

    def test_equality(self):
        same = [Q(k % 3, 6) for k in range(51)]
        output = score.contrast(same, same)
        self.assertEqual(output["equal"], 51)
        self.assertEqual(output["paired_percentiles_pp"], ["0.000000000"] * 2)
        changed = score.contrast([x + Q(1, 10) for x in same], same)
        self.assertEqual(set(changed["paired_percentiles_pp"]), {"0.100000000"})
        self.assertEqual(changed["worse"], 51)

    def test_all_views(self):
        # Fabricated numbers for the test harness only. One close placement
        # removes the strict 1% margin while preserving the nominal reversal.
        fixture = {}
        frozen = {"left": {"decisions": {}}, "right": {"decisions": {}}}
        for task in score.p.TASKS:
            group = fixture[task] = {}
            for i, m in enumerate(score.METHODS):
                group[m] = {
                    k: 1000000 + i * 120000
                    for k in {*score.METRICS, *score.VIEWS, "target_fs"}
                }
                group[m].update(primary_eligible=1, fully_qualified=1)
                group[m].update(fpga=20000 - i * 1000, rtl=m, mapped=m)
            group["binary"]["right_ff"] = 1010000
            frozen["left"]["decisions"][task] = {
                "pick": {
                    k: "direct" for k in ("ticks", "depth", "ideal", "lut", "fpga")
                },
                "comparisons": {"reference": "direct", "challenge": "joint"},
            }
            frozen["left"]["decisions"][task]["pick"]["fpga"] = "joint"
            frozen["right"]["decisions"][task] = {
                "baseline": list(score.METHODS),
                "learned": list(reversed(score.METHODS)),
            }
        summary, tables = score.analyze(fixture, frozen)
        self.assertEqual(summary["rules"]["baseline"]["best"], 51)
        self.assertEqual(summary["rules"]["learned"]["best"], 0)
        self.assertEqual(
            summary["contrasts"]["learned_minus_baseline"]["mean_pp"], "60.000000000"
        )
        ranks = summary["orders"]["all"]["fpga__target_fs"]
        self.assertEqual(ranks["reversed_all_views"], 765)
        self.assertEqual(ranks["both_over_one_percent_all_views"], 714)
        self.assertEqual(summary["minimum_calls"], 51)
        self.assertEqual(summary["budget"]["baseline"][-1]["calls"], 51)
        self.assertEqual(summary["budget"]["learned"][-1]["calls"], 306)
        self.assertEqual(summary["budget"]["learned"][1]["worst_pct"], "60.000000000")
        for fn, size in (
            ("placements", 306),
            ("decisions", 663),
            ("pairs", 765),
            ("budgets", 714),
        ):
            data = csv.DictReader(io.StringIO(tables[fn + ".csv"].decode()))
            self.assertEqual(len(list(data)), size)

    def test_signed_tie(self):
        group = {
            m: {
                **dict.fromkeys([*score.METRICS, *score.VIEWS, "target_fs"], 1),
                "rtl": "x",
                "mapped": m,
            }
            for m in score.METHODS
        }
        rows = list(
            score.pairs(
                "synthetic", group, {"reference": "direct", "challenge": "direct"}
            )
        )
        self.assertEqual(sum(r["challenge"] and r["reference"] for r in rows), 1)
        self.assertTrue(
            all(r["same_rtl"] and not r["same_map"] and r["left_tt"] == 0 for r in rows)
        )


if __name__ == "__main__":
    unittest.main()
