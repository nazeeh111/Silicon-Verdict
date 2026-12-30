"""Exact resource and delivery targets, verified without interval algorithms."""

import json
import unittest
from dataclasses import replace
from fractions import Fraction
from itertools import combinations
from math import ceil
from pathlib import Path
from random import Random

from . import examples, phase, sheets, targets
from .records import Grid, Protocol, parse, predict
from .test_solver import RAW

HERE = Path(__file__).resolve().parent


class Minimum(unittest.TestCase):
    def test_goal_on_controlled_grid(self):
        p = Protocol(Grid.explicit([850000, 969000, 974000]), goal="0.5")
        for cap in (0, 1, 2, 3, None):
            summary = sheets.generate(RAW, p, cap)[0]
            result = summary["coverage_goal"]
            self.assertEqual(result["minimum_settings"], 3)
            self.assertEqual(result["met"], cap in (3, None))
            # The second run can share 974 ps with the edge case only if
            # 974 + 25 + jitter is strictly below 1020 ps.
            if cap == 2:
                self.assertEqual(result["at_limit_requests_fs"], [850000, 974000])
            self.assertEqual(
                result["greatest_delivery_fs"],
                {0: None, 1: None, 2: 20999, 3: 25000, None: 25000}[cap],
            )
            self.assertEqual(result["unlimited_fraction"], "1/2")
        for bad in ("0", "0/0", "1/0", "-1/2", ".5", "12/11", "1e0", True, 0.1, []):
            with self.assertRaises(ValueError):
                replace(p, goal=bad)

    def test_goal_oracle(self):
        """Try every legal menu subset at every error in small unfamiliar jobs."""
        rng = Random(1630)
        for i in range(75):
            pool = tuple(sorted(rng.sample(range(1, 25), 6)))
            keep = tuple(sorted(rng.sample(pool, rng.randint(0, 2))))
            cap = rng.randint(len(keep), 5) if i % 4 else None
            factor = rng.randint(1, 5)
            jitter = rng.randint(0, 3)
            p = Protocol(Grid.explicit(pool), 0, jitter, keep=keep, goal=f"{factor}/5")
            source = [
                b"case,run,lane,method,setup_ps,bit,held,before,after,weight,hold_ps"
            ]
            terms = []
            for row in range(5):
                plans = []
                weight = rng.randint(1, 6)
                for group in ("n", "p"):
                    lo, hi = sorted(rng.sample(range(1, 26), 2))
                    plans.append((lo, hi))
                    for label, cost in [("X", lo), ("Y", hi), ("control", 1)]:
                        bit = "2,0,0,4" if label != "control" else ",,,"
                        source.append(
                            f"{row},{group},{label},{label},0.{cost:03d},{bit},{weight},0".encode()
                        )
                terms.append((plans, weight))
            total = sum(w for _, w in terms)
            threshold = ceil(Fraction(total * factor, 5))
            items = [predict(t, p) for t in parse(b"\n".join(source) + b"\n")]
            sets = [
                q
                for j in range(7)
                for q in combinations(pool, j)
                if set(keep) <= set(q)
            ]

            def earned(subset, e, checks=terms):
                return sum(
                    w
                    for pairs, w in checks
                    if all(
                        any(t - e >= l and t + e < h for t in subset) for l, h in pairs
                    )
                )

            budgeted = [v for v in sets if cap is None or len(v) <= cap]
            best = max(earned(v, jitter) for v in budgeted)
            check = targets.threshold(items, p, cap, total, best)
            self.assertEqual(
                check["minimum_settings"],
                min(
                    (len(v) for v in sets if earned(v, jitter) >= threshold),
                    default=None,
                ),
            )
            self.assertEqual(
                check["greatest_delivery_fs"],
                max(
                    (
                        e
                        for e in range(14)
                        for v in budgeted
                        if earned(v, e) >= threshold
                    ),
                    default=None,
                ),
            )
            self.assertEqual(check["met"], best >= threshold)
            self.assertEqual(
                check["unlimited_fraction"], str(Fraction(earned(pool, jitter), total))
            )

    def test_published_models(self):
        src = examples.encode(examples.adder())
        p = Protocol(Grid(), reversal=True, goal="1/128")
        direct = sheets.generate(src, p, 2)[0]["coverage_goal"]
        self.assertEqual(direct["minimum_settings"], 2)
        self.assertEqual(direct["greatest_delivery_fs"], 26802)
        p = replace(p, rate=16, guard=2000)
        report = sheets.files(src, p, 2)
        self.assertEqual(sheets.recover(report["plan.json"]), (p, 2))
        self.assertIn(b"More settings alone cannot help", report["index.html"])
        rare = json.loads(report["plan.json"])["coverage_goal"]
        self.assertIsNone(rare["minimum_settings"])
        self.assertIsNone(rare["greatest_delivery_fs"])
        self.assertEqual(rare["unlimited_fraction"], "5/17179869184")
        self.assertEqual(rare["perfect_delivery_unlimited_fraction"], "5/17179869184")
        feedback = sheets.generate(
            examples.encode(examples.feedback("binary")),
            Protocol(Grid(), goal="0.3", setup_only=True),
            4,
        )[0]["coverage_goal"]
        self.assertEqual(feedback["minimum_settings"], 5)
        self.assertEqual(feedback["greatest_delivery_fs"], 11730)

    def test_shifted_grid(self):
        actual = phase.run()
        self.assertEqual(sheets.packed(actual), (HERE / "phase.json").read_bytes())
        self.assertEqual(
            [
                (r["first_fs"], r["last_fs"], r["fraction"])
                for r in actual["all_1000_offsets"]
            ],
            [(0, 197, "1/256"), (198, 306, "1/128"), (307, 999, "1/256")],
        )
