"""Independent enumeration over compositions, loss intervals and binary counters."""

import json
import random
import unittest
from collections import defaultdict
from fractions import Fraction as F
from itertools import product

from .decision import assess, complete, evaluate, margins


def profiles(keys, counts):
    out = defaultdict(int)
    for s, n in zip(keys, counts, strict=True):
        for i in range(len(s)):
            out[s[:i] + "*" + s[i + 1 :]] += n
    return tuple(sorted(out.items()))


def tables(total, width):
    if width == 1:
        yield (total,)
    else:
        for j in range(total + 1):
            for tail in tables(total - j, width - 1):
                yield (j, *tail)


def brute(keys, pool, intervals, budget, noise):
    losses = []
    for row in pool:
        size = sum(row)
        low, high = (
            F(sum(n * intervals[k][j] for k, n in zip(keys, row)), size) for j in (0, 1)
        )
        losses.append((low, high))
    lo, hi = min(q[0] for q in losses), max(q[1] for q in losses)
    bad_a = [p for p, (_, v) in zip(pool, losses) if v > budget]
    bad_b = [p for p, (v, _) in zip(pool, losses) if -v > budget]
    if not bad_a or not bad_b:
        return (lo, hi), "decisive", None
    if set(bad_a) & set(bad_b):
        return (lo, hi), "cost_uncertainty", None
    best = []
    for bits in product((0, 1), repeat=len(keys)):

        def tally(row, bits=bits):
            return sum(x * y for x, y in zip(row, bits))

        if all(abs(tally(i) - tally(j)) > 2 * noise for i in bad_a for j in bad_b):
            best.append((max(tally(row) for row in pool), sum(bits)))
    return (
        ((lo, hi), "count", min(best))
        if best
        else ((lo, hi), "counter_too_noisy", None)
    )


class CompletionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keys = [f"{i:03b}" for i in range(8)]
        cls.groups = defaultdict(list)
        for size in range(1, 9):
            for row in tables(size, 8):
                cls.groups[profiles(cls.keys, row)].append(row)

    def test_all_small_tables(self):
        self.assertEqual(sum(map(len, self.groups.values())), 12869)
        for h, pool in self.groups.items():
            f = complete(dict(h))
            actual = {tuple(f.table(q).values()) for q in range(f.low, f.high + 1)}
            self.assertEqual(actual, set(pool))

    def test_unseen_costs(self):
        r = random.Random(714301)
        mix = [x for x in self.groups.items() if len(x[1]) > 1]
        for h, pool in r.sample(mix, 100):
            values = [r.randrange(-8, 9) for _ in self.keys]

            def cost(key, v):
                x = v + (r.choice((-1, 1)) if key.count("1") == 2 else 0)
                return (x, x + r.randrange(5))

            costs = {key: cost(key, v) for key, v in zip(self.keys, values)}
            for budget, error in ((0, 0), (0, 1), (1, 1), (2, 2)):
                want, status, opt = brute(self.keys, pool, costs, budget, error)
                plan = assess(dict(h), costs, budget, error)
                self.assertEqual(tuple(map(F, plan["mean_difference"])), want)
                self.assertEqual(plan["status"], status)
                if status == "count":
                    meter = plan["counter"]
                    self.assertEqual(
                        (meter["worst_increments"], len(meter["events"])), opt
                    )
                    # Check every feasible report against the actual complete tables.
                    for u in range(sum(pool[0]) + error + 1):
                        keep = [
                            row
                            for row in pool
                            if abs(
                                sum(
                                    row[i]
                                    for i, k in enumerate(self.keys)
                                    if k in meter["events"]
                                )
                                - u
                            )
                            <= error
                        ]
                        args = {"events": meter["events"], "count": u, "error": error}
                        if keep:
                            ans = assess(dict(h), costs, budget, error, args)
                            self.assertTrue(ans["eligible"])
                            self.assertEqual(ans["alternatives"], len(keep))
                            self.assertEqual(
                                tuple(map(F, ans["mean_difference"])),
                                brute(self.keys, keep, costs, budget, error)[0],
                            )
                        else:
                            with self.assertRaises(ValueError):
                                assess(dict(h), costs, budget, error, args)

    def test_four_bits_unbalanced_and_large(self):
        # Changed units, four coordinates and an uneven reference histogram.
        keys = [f"{i:04b}" for i in range(16)]
        pool = [
            tuple((j % 5) + q * ((-1) ** k.count("1")) + 3 for j, k in enumerate(keys))
            for q in range(-3, 5)
        ]
        h = dict(profiles(keys, pool[0]))
        costs = {k: (((-1) ** k.count("1")) * 20,) * 2 for k in keys}
        f = complete(h)
        self.assertEqual(f.high - f.low, 7)
        self.assertEqual(assess(h, costs, 1, 2)["status"], "count")
        expected = brute(keys, pool, costs, 1, 2)
        p = assess(h, costs, 1, 2)["counter"]
        self.assertEqual((p["worst_increments"], len(p["events"])), expected[2])
        large = assess({k: v * 10**24 for k, v in h.items()}, costs, 1, 999)
        self.assertEqual(large["alternatives"], 7 * 10**24 + 1)

    def test_negative_meter_and_tolerance(self):
        row = {k: 2 for k in self.keys}
        h = margins(row)
        costs = {s: (-1) ** s.count("1") for s in row}
        r = assess(h, costs, 0, 0, {"events": ["001"], "count": 2, "error": 0})
        self.assertEqual(r["eligible"], ["left", "right"])
        self.assertEqual(assess(h, costs, 1)["eligible"], ["left", "right"])
        self.assertEqual(assess(h, costs, 0)["counter"]["max_count_error"], 3)
        self.assertEqual(assess(h, costs, 0, 4)["status"], "counter_too_noisy")
        self.assertEqual(
            assess(h, {s: [-1, 1] for s in row})["status"], "cost_uncertainty"
        )

    def test_bad_requests(self):
        row = {k: 1 for k in self.keys}
        h = margins(row)
        request = {
            "schema": "sv-pair-risk-v1",
            "margins": h,
            "differences": row,
            "counter_error": 0,
            "regret_budget": "0.00",
        }
        self.assertEqual(evaluate(json.dumps(request))["eligible"], ["right"])
        bad = [
            {"extra": 0},
            {"counter_error": True},
            {"margins": h | {"0*1": 5}},
            {"differences": row | {"000": True}},
            {"regret_budget": -1},
            {"differences": row | {"000": [2, 1]}},
            {"margins": h | {"**1": 1}},
            {"differences": row | {"110": 0.1}},
            {"reading": {"events": ["001", "001"], "count": 1, "error": 0}},
            {"margins": {k: 0 for k in h}},
        ]
        for changes in bad:
            with self.assertRaises(ValueError):
                evaluate(json.dumps(request | changes))
        with self.assertRaises(ValueError):
            evaluate('{"counter_error":0,' + json.dumps(request)[1:])
