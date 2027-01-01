"""Validate standby selection independently of the browser and recovery search."""

import csv
import itertools
import json
import random
import unittest
from fractions import Fraction as F

from . import availability
from .cli import CASES
from .replay import HERE


def brute(family, error):
    """Select families of plans directly. A missing wire must spare some member."""
    valid = [(w, v) for w, v in family.items() if v > error]
    best = None
    for size in range(1, len(valid) + 1):
        for chosen in itertools.combinations(valid, size):
            wired = [set(x[0]) for x in chosen]
            if set.intersection(*wired):
                continue
            pool = tuple(sorted(set.union(*wired)))
            witness = (len(pool), -min(x[1] for x in chosen), pool)
            if best is None or witness < best:
                best = witness
    return best


class Standby(unittest.TestCase):
    def test_against_subfamilies(self):
        rng = random.Random(99636)
        for _ in range(250):
            n = rng.randrange(2, 9)
            options = list(itertools.combinations(range(n), rng.randrange(1, n)))
            rng.shuffle(options)
            family = {
                choice: F(rng.randrange(1, 10), 10)
                for choice in options[: rng.randrange(10)]
            }
            error = F(rng.randrange(0, 10), 10)
            observed = availability.recover(family, error)
            oracle = brute(family, error)
            if oracle is None:
                self.assertIsNone(observed)
                continue
            self.assertEqual(
                (len(observed.pool), -observed.limit, observed.pool), oracle
            )
            self.assertEqual(set(observed.plans), set(observed.pool))
            for lost, group in observed.plans.items():
                self.assertNotIn(lost, group)
                self.assertTrue(set(group) < set(observed.pool))
                self.assertGreaterEqual(family[group], observed.limit)
                self.assertGreater(observed.limit, error)
        with self.assertRaises(ValueError):
            availability.recover({}, F(-1))

    def test_actual_ledger(self):
        ledger = json.loads((HERE / "availability.json").read_text())
        self.assertEqual(ledger, availability.ledger())
        self.assertEqual(len(ledger), 6)
        rows = list(csv.DictReader((HERE / "thresholds.csv").read_text().splitlines()))
        for case, model in CASES.items():
            records = [r for r in rows if r["model"] == model]
            groups = {
                frozenset(r["wire_names"].split(","))
                for r in records
                if r["catalog"] == "all_working_minimum"
            }
            wires = set.union(*map(set, groups))
            # Wires absent from this union cannot complete a surviving plan.
            # Each pool that works must contain a successful set plus
            # one wire. Check every such enlargement at zero tolerance.
            for group in groups:
                for j in wires - group:
                    pool = group | {j}
                    self.assertFalse(
                        all(pool - {missing} in groups for missing in pool)
                    )
            ensemble = set(
                next(
                    r["wire_names"]
                    for r in records
                    if r["catalog"] == "survived_bounds" and r["global_best"] == "1"
                ).split(",")
            )
            kept = {i for i in ensemble if ensemble - {i} in groups}
            self.assertEqual(ledger[case]["survivors"], len(kept))
            self.assertEqual(
                kept, {k for k, v in ledger[case]["lost"].items() if F(v) > 0}
            )
        self.assertEqual(ledger["direct112"]["survivors"], 1)
        self.assertEqual(ledger["neural108"]["worst_ff"], "0.017256698464")
        self.assertEqual(
            [k for k, v in ledger.items() if v["pool"]],
            ["neural108", "neural108-first"],
        )
