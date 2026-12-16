"""Cross-check rational extrema against all corners and saved stimulus identities."""

import copy
import json
import unittest
from fractions import Fraction as F
from itertools import product

from . import allowance as a
from . import assess, extract
from . import protocol as p


class Lead(unittest.TestCase):
    def test_equality_is_new(self):
        row = {"lane": 3, "setting": "trial", "input": "active"}
        scores = [
            dict(row, changed=False, lead=(1, 2, 3)),
            dict(row, changed=True, lead=(2, 3, 4)),
            dict(row, changed=False, lead=(0, 2, 2)),
        ]
        for g in (F(i, 4) for i in range(21)):
            outcomes = [
                all(
                    (v >= g) == r["changed"]
                    for v, r in zip(values, scores, strict=True)
                )
                for values in product(*(r["lead"] for r in scores))
            ]
            for test, i, j in ((all, 2, 0), (any, 0, 2)):
                limits = a.interval(scores, i, j)
                self.assertEqual(
                    test(outcomes),
                    F(limits["open_lower_ps"]) < g <= F(limits["closed_upper_ps"]),
                )
        self.assertFalse(a.interval(scores, 1, 0)["feasible"])

    def test_brackets(self):
        for vals in (["0", "0.5", "0.54", "1"], ["0", "0.54", "0.54", "1"]):
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                extract.take_edges([[str(i), v] for i, v in enumerate(vals)])
        left = ["7.5000e-8", "0.3"]
        right = ["7.5004e-8", "0.66"]
        self.assertEqual(a.edge([left, right], 1, 4), (75000, 75000 + F(8, 3), 75004))
        for x, y, s, h in (
            (left, right, 1, 2),
            (left, right, 0, 4),
            (right, left, 0, 4),
        ):
            with self.assertRaises(ValueError):
                a.edge([x, y], s, h)

    def test_pinned_samples(self):
        baseline = json.loads(extract.PATH.read_bytes())
        self.assertEqual(a.digest(extract.PATH.read_bytes()), a.SAMPLES)
        result = assess.assess()
        rows = a.reduce(baseline, result)
        summary = a.summary(rows)
        self.assertFalse(result["original_eligible"] or result["physical"])
        self.assertEqual((summary["rows"], summary["new"]), (48, 22))
        self.assertTrue(summary["linear"]["feasible"])
        span = F(summary["linear"]["signed_gap_ps"])
        self.assertLess(F(78, 1000), span)
        self.assertLess(span, F(79, 1000))
        design = summary["resolution"]
        self.assertEqual(F(design["example_ps"]), F("175.08"))
        self.assertEqual(F(design["strict_lead_radius_ps"]) * 2, span)
        self.assertEqual(F(design["strict_per_crossing_radius_ps"]) * 4, span)
        self.assertEqual(design["minimum_replacements"], 12)
        self.assertEqual(
            {(c, k) for _, c, k in design["rows"]}, {("executed", 3), ("stored", 6)}
        )
        # A missing replacement can never work, regardless of which other
        # brackets are collapsed onto their interpolated values.
        affected = [
            r
            for r in rows
            if [r[k] for k in ("setting", "input", "lane")] in design["rows"]
        ]

        def solve(skip=None, radius=F(0)):
            adjusted = []
            for r in rows:
                v = r["lead"][1]
                adjusted.append(
                    dict(r, lead=(v - radius, v, v + radius))
                    if r in affected and r is not skip
                    else r
                )
            return a.interval(adjusted, 2, 0)["feasible"]

        self.assertTrue(solve(radius=F("0.039")))
        self.assertFalse(solve(radius=span / 2))
        for r in affected:
            self.assertFalse(solve(skip=r))
        for g, fits in [(F("175.12371809"), False), (F("175.08"), True)]:
            self.assertEqual(
                all((row["lead"][1] >= g) == row["changed"] for row in rows), fits
            )
        bound = summary["all_in_closed_boxes"]
        self.assertEqual(F(bound["signed_gap_ps"]), F("-17.84010586"))
        self.assertEqual(bound["old"], ["step8tight", "executed", 3])
        self.assertEqual(bound["new"], ["step8loose", "stored", 6])
        self.assertFalse(bound["feasible"])
        self.assertTrue(summary["some_in_closed_boxes"]["feasible"])
        self.assertFalse(summary["approved"] or summary["admitted_for_original_test"])

        def corrupt(n):
            copy_of = copy.deepcopy(baseline)
            w = copy_of["traces"]["step8tight"]["executed"]
            lane = w["lanes"][2]
            if n == 0:
                del copy_of["traces"]["step2loose"]
            if n == 1:
                lane["data"][0][0] = "7.9e-8"
            if n == 2:
                lane["clock"][0][1] = "1.0"
            if n == 3:
                lane["bit"] = 1
            if n == 4:
                lane["least_favorable_tail_v"] = "0.21600000000000001"
            if n == 5:
                lane["output"] = lane["data"]
            if n == 6:
                w["lanes"][2], w["lanes"][3] = w["lanes"][3], w["lanes"][2]
            if n == 7:
                w["raw_sha256"] = "0" * 64
            if n == 8:
                del w["lanes"][2]
            return copy_of

        for i in range(9):
            with self.subTest(fault=i), self.assertRaises(ValueError):
                a.reduce(corrupt(i), result)

    def test_missing_strict_input(self):
        self.assertEqual(p.forecast("stored", "step4loose"), [1, 1, 0, 0])
        vector = {
            "bits": [1, 1, 0, 0],
            "state": "qualified",
            "faults": [],
            "strict": {"passes": True, "input": {"valid": False}, "issues": []},
            "arrival_relative_ps": [2, 3, 4, 5],
        }
        verdict = assess.outcome("stored", "step4loose", vector)
        self.assertFalse(verdict["qualified"] or verdict["hit"])


if __name__ == "__main__":
    unittest.main()
