"""Mechanically constructed examples only. No challenge outcomes are loaded."""

import copy
import random
import unittest
from fractions import Fraction as Q
from statistics import mean

import scoreboard as s
import verdict as report


def fake(gaps=None):
    near = gaps or [50000] * 8
    states = {
        m: {
            k: 1000000 + (0 if j == 0 else near[i] if j == 1 else j * 50000)
            for i, k in enumerate(s.RAW)
        }
        for j, m in enumerate(s.METHODS)
    }
    predictor = {m: {k: 1 for k in s.SELECTORS} for m in s.METHODS}
    predictor["split"]["calibrated"] = 0
    choices = {
        "pick": {k: "split" if k == "calibrated" else "signed" for k in s.SELECTORS},
        "pairs": {a + "+" + b: a for a, b in s.PAIRS},
    }
    return predictor, choices, {k: k for k in states}, states


def synthetic_slots():
    book = {
        "sample": [str(i) for i in range(24)],
        "stress": [str(i) for i in range(24, 32)],
    }
    _, pick, _, values = fake()
    panels = {k: {} for k in ("map", *s.RAW)}
    prep = {
        "map": {"ideal": {"period_fs": 1000000}},
        "identities": {"base": "fixture"},
        "fpga": {"ticks": 1, "depth": 1, "route_ps": 1},
    }
    choices = {}
    timing = {
        "period_fs": 1000000,
        "hold_fs": 10,
        "setup_slack_fs": [19000000] * 8,
        "hold_slack_fs": [10] * 8,
        "setup_path": ["bankA1", 0],
        "hold_path": ["bankB7", 1],
        "limit_violations": 0,
        "signal_annotation": True,
        "missing_checks": False,
    }
    for key in book["sample"] + book["stress"]:
        choices[key] = {
            **pick,
            "adjustment_fs": {m: "-1" if m == "split" else "0" for m in s.METHODS},
            "calibrated_fs": {
                m: "999999" if m == "split" else "1000000" for m in s.METHODS
            },
        }
        for m in s.METHODS:
            full = key + "_" + m
            panels["map"][full] = prep
            for phase, period in values[m].items():
                metric = {
                    **timing,
                    "period_fs": period,
                    "setup_slack_fs": [20000000 - period] * 8,
                }
                routed = {
                    "eligible": True,
                    "views": {k: dict(metric) for k in s.CORNERS},
                    "nets": 24,
                    "cells": 7,
                    "cap_af": 150,
                    "drc": 0,
                    "antenna": 0,
                    "connectivity": {
                        "nets": 24,
                        "terminals": 48,
                        "nodes": 98,
                        "resistors": 53,
                        "different_pins": 0,
                        "disconnected": 0,
                        "sta_exceptions": 0,
                    },
                }
                panels[phase][full] = {"issues": [], "routed": routed}
    return book, choices, panels


class Comparisons(unittest.TestCase):
    def test_interval(self):
        values = [Q(-54, 123), Q(21, 873), Q(1, 3), Q(7, 8)]
        p = s.uncertainty(values)
        rng = random.Random(97127)
        estimators = sorted(
            mean(rng.choice(values) for _ in range(4)) for _ in range(10000)
        )
        self.assertEqual(p["paired_interval"], [estimators[249], estimators[9749]])
        omit = [mean(values[:j] + values[j + 1 :]) for j in range(4)]
        self.assertEqual(p["omit_one"], [min(omit), max(omit)])
        self.assertEqual(p["wins"], 1)

    def test_strict_matched_order(self):
        def examine(gaps):
            return s.evaluate(*fake(gaps))["pairs"]["signed+split"]

        for d in (50000, 49999, -50000):
            self.assertEqual(examine([d] * 8)["robust_25ps"], "unresolved")
        self.assertEqual(examine([50001] * 8)["robust_25ps"], "first")
        self.assertEqual(examine([-50001] * 8)["robust_25ps"], "second")
        result = examine([0, -50001] + [50001] * 6)
        self.assertTrue(result["mixed_tie"] and result["matched_reversal"])
        self.assertEqual(result["robust_25ps"], "unresolved")
        self.assertEqual(result["changes"]["ideal"], "left_tie")
        self.assertEqual(result["changes"]["calibrated"], "reversed")

    def test_dont_reselect(self):
        v = fake()
        v[3]["signed"].update(
            {
                "order-left": 950000,
                "order-right": 1350000,
                "both-left": 950000,
                "both-right": 850000,
            }
        )
        row = s.evaluate(*v)
        search = row["search"]["representations"]
        self.assertEqual(search["choice"], "signed+order")
        self.assertEqual(search["right"]["saved_fs"], -350000)
        self.assertEqual(search["right"]["excess_fs"], 500000)
        self.assertEqual(row["difference"], Q(-200, 7))
        self.assertEqual(
            row["presentation"]["signed"]["right"]["interaction_fs"], -500000
        )
        self.assertEqual(row["policies"]["ideal"]["ties"], list(s.METHODS))
        self.assertEqual(s.summary({"only": row})["paired"]["omit_one"], None)

    def test_forbidden_selection_and_missing(self):
        v = fake()
        for i in range(3):
            bad = copy.deepcopy(v)
            if i == 0:
                del bad[3]["fold"]["both-right"]
            elif i == 1:
                bad[1]["pick"]["ideal"] = "direct"
            else:
                bad[3]["direct"]["order-right"] = True
            with self.assertRaises(ValueError):
                s.evaluate(*bad)
        self.assertIsNone(s.cohort(["a", "b"], {}, "tt")["complete_cases"])

    def test_headline_and_loss(self):
        q, choices, panels = synthetic_slots()
        summary, tables = report.analyse(q, choices, panels)
        sample = summary["cohorts"]["sample"]["tt"]
        self.assertFalse(sample["lower_loss_prediction"])
        self.assertEqual(sample["cohort"]["paired"]["mean"], 5)
        self.assertEqual(sample["cohort"]["paired"]["changed_label"], 24)
        self.assertEqual(sample["cohort"]["paired"]["changed_map_bytes"], 0)
        self.assertIsNone(summary["cohorts"]["stress"]["tt"]["lower_loss_prediction"])
        self.assertEqual(len(tables["qualified"]), 32)
        bad = panels["order-left"]["0_fold"]
        bad["routed"]["views"]["ff"]["limit_violations"] = 1
        with self.assertRaises(ValueError):
            report.analyse(q, choices, panels)
        bad["issues"] = ["ff_electrical"]
        panels["both-right"]["1_signed"] = {"failure": "forced"}
        summary, tables = report.analyse(q, choices, panels)
        self.assertEqual(set(tables["excluded"]), {"0", "1"})
        self.assertEqual(summary["inventory"]["unqualified_slots"], 2)
        for corner in s.CORNERS:
            current = summary["cohorts"]["sample"][corner]
            self.assertIsNone(current["cohort"])
            self.assertIsNone(current["lower_loss_prediction"])
            self.assertEqual(current["complete_cases"]["n"], 22)
            self.assertIsNotNone(summary["cohorts"]["stress"][corner]["cohort"])


if __name__ == "__main__":
    unittest.main()
