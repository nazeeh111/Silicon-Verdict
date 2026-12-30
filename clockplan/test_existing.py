"""Independently check extension decisions at fixed and irregular settings."""

import itertools
import random
import unittest
from dataclasses import replace

from . import audit, examples, sheets, solve
from .records import Grid, Protocol
from .test_solver import RAW, direct, panel


class Existing(unittest.TestCase):
    def test_irregular_pinned_subsets(self):
        rng = random.Random(5055)
        for _ in range(360):
            points = sorted(rng.sample(range(2, 35), 9))
            jobs = {
                i: (
                    tuple(
                        tuple(sorted(rng.choices(points, k=2)))
                        for _ in range(rng.randrange(1, 5))
                    ),
                    rng.randrange(1, 8),
                )
                for i in range(rng.randrange(1, 12))
            }
            cap = rng.randrange(0, 6)
            keep = tuple(sorted(rng.sample(points, rng.randint(0, cap))))
            value, actual = solve.solve(jobs, cap, keep)
            best = max(
                (direct(jobs, s, 0), -len(s))
                for count in range(len(keep), cap + 1)
                for s in itertools.combinations(points, count)
                if set(keep) <= set(s)
            )
            self.assertEqual((value, -len(actual)), best)
            self.assertTrue(set(keep) <= set(actual))
            self.assertTrue(audit.possible(jobs, cap, value, keep))
            self.assertFalse(audit.possible(jobs, cap, value + 1, keep))
            self.assertFalse(audit.possible(jobs, len(actual) - 1, value, keep))

    def test_keep_even_if_unhelpful(self):
        p = Protocol(Grid(), keep=(811000,))
        candidates = panel(RAW, p)
        for k in (1, 2, 3, 4, None):
            r = solve.optimize(candidates, p, k)
            audit.check(candidates, p, k, r)
            self.assertIn(811000, r.points)
            self.assertEqual(len(r.minimum), 3)
        self.assertEqual(solve.optimize(candidates, p, 1).value, 0)
        with self.assertRaises(ValueError):
            solve.optimize(candidates, p, 0)
        for bad in ((1,), (123400,), (811000, 811000), (900000, 810000)):
            with self.assertRaises(ValueError):
                replace(p, keep=bad)
        with self.assertRaises(ValueError):
            audit.check(
                candidates, p, 1, replace(solve.optimize(candidates, p, 1), points=())
            )
        s, _, _ = sheets.generate(RAW, p, 3)
        self.assertEqual(s["alternative"]["covered_weight"], 2)
        self.assertEqual(s["covered_weight"], 1)
        self.assertEqual(s["alternative"]["gain_weight"], 1)

    def test_retained_adder_cliff(self):
        p = Protocol(Grid(), reversal=True, keep=(47901000,))
        raw = examples.encode(examples.adder())
        s, _, _ = sheets.generate(raw, p, 2)
        self.assertEqual(s["fraction"], "129/8388608")
        self.assertEqual(s["alternative"]["fraction"], "1/128")
        self.assertEqual(s["alternative"]["requests_fs"], [44815000, 45202000])
        self.assertEqual(s["last_delivery_fs"], 56332)

    def test_unused_and_one_femtosecond_later(self):
        p = Protocol(
            Grid.explicit([850000, 969000, 974000]), keep=(850000, 969000, 974000)
        )
        s = sheets.files(RAW, p, 3)
        self.assertEqual(sheets.recover(s["plan.json"]), (p, 3))
        rows = sheets.generate(RAW, p, 3)[0]
        self.assertEqual(rows["full_cover_lower_bound"], [])
        self.assertEqual(rows["last_delivery_fs"], 25000)
        self.assertEqual(rows["one_fs_more_weight"], 1)
        self.assertEqual(rows["alternative"]["gain_weight"], 0)
