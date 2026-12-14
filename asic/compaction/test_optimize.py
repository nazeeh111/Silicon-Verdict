"""Small instances checked by enumeration, including odd-cycle packing gaps."""

import unittest
from copy import deepcopy
from itertools import combinations
from random import Random

from . import optimize, verify


class Optimal(unittest.TestCase):
    def test_triangle(self):
        domains = {0: 0b011, 1: 0b110, 2: 0b101}
        answer = optimize.solve(domains)
        row = dict(answer, launch=0, start=None)
        score = verify.count(row, domains)
        self.assertEqual((score["incompatible"], score["commands"]), (1, 2))
        self.assertGreater(score["proof"], 0)
        for k, bad in (
            ("incompatible", [0, 1]),
            ("proof", []),
            ("proof", row["proof"] * 2),
            ("proof", [2**30]),
            ("commands", [0]),
            ("commands", [0, 0, 2]),
            ("required", 5),
            ("deduplicated", [1, 2]),
        ):
            record = deepcopy(row)
            record[k] = bad
            with self.subTest(key=k, value=bad), self.assertRaises(ValueError):
                verify.count(record, domains)

    def test_against_exhaustive(self):
        rng = Random(94532)
        for _ in range(360):
            n = rng.randint(2, 9)
            domains = {j: rng.randrange(1, 2**n) for j in range(rng.randint(2, 15))}
            ans = optimize.solve(domains)
            row = dict(ans, launch=0, start=None)
            verify.count(row, domains)
            actual = None
            for i in range(1, n + 1):
                if any(
                    all(any(m & (1 << u) for u in trial) for m in domains.values())
                    for trial in combinations(range(n), i)
                ):
                    actual = i
                    break
            self.assertEqual(len(row["commands"]), actual)
            left = list(domains.values())
            serial = []
            while left:
                x = max(range(n), key=lambda v: sum(1 for m in left if m & (1 << v)))
                serial.append(x)
                left = [m for m in left if not m & (1 << x)]
            self.assertEqual(serial, row["greedy"])

    def test_stripes(self):
        for i in range(16):
            one = verify.stripe(i, 1)
            zero = verify.stripe(i, 0)
            self.assertFalse(one & zero)
            self.assertEqual(one | zero, verify.WHOLE)
            self.assertEqual(one, verify.incidence.INPUTS[i])
            self.assertEqual(one.bit_count(), 32768)
