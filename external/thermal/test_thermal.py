"""Properties of the external FPGA score, including all ternary decisions."""

import itertools
import unittest
from fractions import Fraction
from unittest.mock import patch

from . import analysis as a
from . import issue, receipt
from . import rule as r


class Temperature(unittest.TestCase):
    def test_metadata(self):
        d = receipt.axes()
        self.assertEqual(r.bounds()["number_per_target"], 41200)
        self.assertIs(d["read_counter_values"], False)
        self.assertEqual(d["silicon_verdict_devices"], 0)
        self.assertEqual(
            d["metadata"]["LEFT-LOWER"]["placements"]["x_coordinates"], [1625]
        )
        self.assertEqual(r.WIDTHS["LEFT-LOWER"], 1600)

    def test_partition_and_order(self):
        one = list(range(50))
        two = one[::2] + one[1::2]
        self.assertEqual(r.order(one), [two[x] for x in r.order(two)])
        with self.assertRaisesRegex(ValueError, "board"):
            r.order([0] * 50)
        for name, n in r.WIDTHS.items():
            ids = r.quartets(name)
            self.assertEqual(sorted(itertools.chain.from_iterable(ids)), list(range(n)))
            self.assertEqual(len(ids) * 4, n)
        self.assertEqual(
            r.bounds()["grouping"],
            "45b7c9c6766d77e0cbe0f3d640c1971ec20cd99627bf9a997444dd2c31b4eed3",
        )

    def test_ternary(self):
        for s in itertools.product((-1, 0, 1), repeat=4):
            for x, y in ((7, 8), (9, 7), (9, 9), (r.MAXIMUM - 1, r.MAXIMUM - 2)):
                outcomes = r.observe(s, x, y)
                for j, p in enumerate(s):
                    cost, bad, tie, strict, flip, different, wins, losses = outcomes[j]
                    self.assertEqual(tie, p == 0)
                    self.assertEqual(strict, p != 0 and x != y)
                    self.assertEqual(flip, (y - x) * p < 0)
                    self.assertEqual(different, (s[1] > 0) != (p > 0))
                    actual = (x, y)[int(p > 0)]
                    baseline = (x, y)[int(s[1] > 0)]
                    self.assertEqual(bad, actual != max(x, y))
                    self.assertEqual(wins, actual > baseline)
                    self.assertEqual(losses, actual < baseline)
                    value = Fraction(max(x, y), actual) - 1
                    self.assertEqual(cost, int(value * 100 * r.SCALE))

    def test_equal_ratios(self):
        training = [[v, v + 1, v + 2, v + 3] for v in range(1, 26)]
        donor, rates = r.train(training, [[2 * x for x in row] for row in training])
        self.assertEqual(donor, [26, 28, 30, 32])
        self.assertEqual(rates, [Fraction(2, 1)] * 4)
        for v in (0, 1, -1):
            self.assertEqual(
                r.scaled_order([12, 13, 12 + v, 15], rates, [0, 1, 2, 3]), v
            )
        with self.assertRaises(ValueError):
            r.train(training[:-1], training)

    def test_unequal_information_and_ties(self):
        preds = [(-1, 0, 1, -1)]
        rows = a.summarize_one(preds, [4, 3, 3, 6], [[0, 1, 2, 3]])
        self.assertEqual(rows[0], 1)
        self.assertEqual(rows[1][2][5:], [1, 0, 0])
        self.assertEqual(len(a.methods(45)), 4)
        self.assertEqual(len(a.methods(55)), 5)
        with self.assertRaises(ValueError):
            a.summarize_one(preds, [1, 2, r.MAXIMUM, r.MAXIMUM], [[0, 1, 2, 3]])

    def test_block_arithmetic(self):
        q = a.paired([0] * 24 + [25], 1)
        self.assertEqual(q["mean_pp"], "1.000000000")
        self.assertEqual(q["omit_one_pp"], ["0.000000000", "1.041666667"])
        self.assertEqual(q["paired_95_pp"], ["0.000000000", "3.000000000"])
        self.assertEqual(q["board_better_equal_worse"], [0, 24, 1])
        self.assertEqual(a.pp(-1, 2 * r.SCALE), "0.000000000")
        self.assertEqual(a.pp(-3, 2 * r.SCALE), "-0.000000002")
        self.assertEqual(len(a.samples()), a.DRAWS)
        self.assertEqual(set(b"".join(a.samples())), set(range(r.N)))
        with self.assertRaises(ValueError):
            a.summary({}, 55)

    def test_fail_closed(self):
        with patch.object(receipt, "ISSUE", None), patch.object(issue, "panel") as read:
            with self.assertRaisesRegex(ValueError, "no sealed"):
                a.evaluate(None, False)
            read.assert_not_called()
        with patch.object(issue, "panel") as read:
            with self.assertRaisesRegex(ValueError, "forecast"):
                a.score({}, {"schema": "invalid"}, {})
            read.assert_not_called()

    def test_bad_median(self):
        q = r.quality()
        q["zero"] = 1
        self.assertTrue(r.valid(q))
        q["uint32_max_median"] = 1
        self.assertFalse(r.valid(q))
        with self.assertRaises(ValueError):
            r.observe([1, 1], 0, 1)
