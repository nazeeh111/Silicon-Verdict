"""Independent accounting from the frozen truth tables and per-program charges."""

import csv
import json
import unittest
from collections import Counter

from . import judge


class OutOfFamily(unittest.TestCase):
    def setUp(self):
        self.results = judge.replay()
        with (judge.ROOT / "first.csv").open() as f:
            self.rows = list(csv.DictReader(f))

    def test_primary(self):
        record = json.loads((judge.ROOT / "trial.json").read_bytes())
        self.assertEqual(len(record["runs"]), 11)
        self.assertEqual(sum(len(g["results"]) for g in record["runs"]), 2827)
        self.assertEqual(len(self.rows), 257)
        self.assertEqual(len({(r["class_a"], r["class_b"]) for r in self.rows}), 257)
        histogram = Counter()
        misses = Counter()
        for r in self.rows:
            a, b = r["sparse_uniform_12"], r["sparse_weighted_12"]
            histogram[(a == r["minimum"], b == r["minimum"])] += 1
            misses[(bool(a), bool(b))] += 1
        self.assertEqual(
            histogram,
            {
                (True, True): 116,
                (False, False): 108,
                (True, False): 21,
                (False, True): 12,
            },
        )
        self.assertEqual(
            misses, {(True, True): 250, (True, False): 5, (False, True): 2}
        )
        self.assertEqual(
            self.results["weight_minus_uniform"]["sparse"]["optimal_change"], -9
        )

    def test_portfolio(self):
        for r in self.rows:
            for name in ("uniform", "weighted"):
                values = [r["sparse_original_12"], r["sparse_" + name + "_12"]]
                valid = [int(v) for v in values if v]
                self.assertEqual(
                    r["original_plus_" + name], str(min(valid)) if valid else ""
                )
        for name, stats in self.results["methods"].items():
            actual = [r[name] for r in self.rows if r[name]]
            self.assertEqual(len(actual), stats["solved"])
            self.assertEqual(
                sum(r[name] == r["minimum"] for r in self.rows), stats["optimal"]
            )
            self.assertEqual(
                sum(int(r[name]) - int(r["minimum"]) for r in self.rows if r[name]),
                stats["gap_sum_on_solved"],
            )

    def test_cost_negative(self):
        with self.assertRaisesRegex(ValueError, "undercuts"):
            judge.compare([10], [20], [20])
        with self.assertRaises(ValueError):
            judge.compare([20], [], [20])
