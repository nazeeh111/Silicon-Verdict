"""Independent certificate checks for both the minimax and empirical budgets."""

import csv
import json
import unittest
from fractions import Fraction
from itertools import combinations, product

from manufacturing.records import formatted

from . import allocation as opt
from . import mapping, specific
from .design import TABLE


def enumerate_candidates():
    with TABLE.open() as f:
        rows = [row for row in csv.DictReader(f) if row["layout"].endswith("-matched")]
    groups = {}
    for row in rows:
        key = (row["corner"], int(row["carry"]), int(row["k"]))
        pair = groups.setdefault(key, [None] * 4)
        ix = 0 if row["layout"] == "carrytile-matched" else 2
        pair[ix : ix + 2] = [int(row["bit0"]), int(row["bit1"])]
    if len(groups) != 198 or any(None in bits for bits in groups.values()):
        raise ValueError("missing data")
    mandatory = [0] * 4
    available = [0] * 4
    for (_, _, k), bits in groups.items():
        for i, b in enumerate(bits):
            if k <= 4:
                mandatory[i] |= 1 << b
            if k <= 7:
                available[i] |= 1 << b

    def failure(masks, limit):
        # Integer counts, not a probability or a union bound.
        losses = dict.fromkeys(("ff", "tt", "ss"), 0)
        for (corner, _, k), bits in groups.items():
            if k <= limit:
                bad = 0
                for i, bit in enumerate(bits):
                    bad |= (~masks[i]) & (1 << bit)
                weight = 1 << (64 - min(k + 1, 32))
                losses[corner] += weight - (weight >> bad.bit_count())
        return losses

    optional = [
        (i, j)
        for i, j in product(range(4), range(8))
        if (available[i] ^ mandatory[i]) & (1 << j)
    ]
    for k in range(len(optional) + 1):
        for selected in combinations(optional, k):
            masks = mandatory.copy()
            for i, j in selected:
                masks[i] |= 1 << j
            yield masks, failure(masks, 7), failure(masks, 32)


class Budget(unittest.TestCase):
    def test_all_actual_masks(self):
        claimed = specific.solve()
        self.assertEqual(
            (mapping.RECORDS / "specific.json").read_bytes(), formatted(claimed)
        )
        self.assertEqual(claimed["minimum"], 21)
        self.assertEqual(claimed["necessary_positions"], 16)
        prefix_count = full_count = total = 0
        for masks, prefix, full in enumerate_candidates():
            total += 1
            cost = sum(m.bit_count() for m in masks)
            if cost <= 21 and max(prefix.values()) * 200 <= (1 << 65):
                prefix_count += 1
                self.assertEqual(cost, 21)
                if max(full.values()) * 200 <= (1 << 65):
                    full_count += 1
                    self.assertEqual(masks, [0x17, 0x79, 0x37, 0x7F])
                    answer = claimed["optimal"][0]
                    self.assertEqual([int(s, 16) for s in answer["masks"]], masks)
                    self.assertEqual(
                        {k: Fraction((1 << 65) - v, 1 << 65) for k, v in full.items()},
                        {
                            k: Fraction(v)
                            for k, v in answer["conditional_coverage"].items()
                        },
                    )
        self.assertEqual((total, prefix_count, full_count), (256, 2, 1))
        self.assertEqual(len(claimed["optimal"]), 1)

    def test_adversarial_positions_without_matching_solver(self):
        masks = (0x17, 0x79, 0x37, 0x7F)
        taps = {
            (i, b) for i, mask in enumerate(masks) for b in range(32) if mask & (1 << b)
        }
        # Up through k=7 enumerate every target tuple. Once four distinct
        # unprotected demands occur no future class can require more.
        hidden = Fraction(0)
        for k in range(8):
            worst = max(
                len({bit for i, bit in enumerate(bits) if (i, bit) not in taps})
                for bits in product(range(k + 1), repeat=4)
            )
            hidden += Fraction(1, 1 << (k + 1)) * (1 - Fraction(1, 2**worst))
        self.assertEqual(worst, 4)
        hidden += Fraction(1, 256) * Fraction(15, 16)
        self.assertEqual(1 - hidden, Fraction(1463, 2048))
        self.assertEqual(1 - hidden, specific.adversarial(taps))

    def test_construction(self):
        for n, lanes in product(range(1, 4), repeat=2):
            for masks in product(range(1 << n), repeat=lanes):
                cost = sum(x.bit_count() for x in masks)
                probability = Fraction(0)
                for k in range(n + 1):
                    targets = opt.rotations(n, masks, k)
                    self.assertTrue(all(0 <= i <= min(k, n - 1) for i in targets))
                    bits = {
                        bit
                        for mask, bit in zip(masks, targets, strict=True)
                        if not mask & (1 << bit)
                    }
                    probability += Fraction(1, 2 ** (min(n, k + 1) + len(bits)))
                self.assertLessEqual(probability, opt.optimum(n, lanes, cost))

    def test_plateaus_and_breaks(self):
        data = json.loads((mapping.RECORDS / "allocations.json").read_bytes())
        self.assertEqual(data["checked_ordered_allocations"], 74954)
        for m in range(1, 9):
            for b in range(32 * m + 1):
                self.assertGreaterEqual(
                    opt.optimum(32, m, b), opt.optimum(32, m, b, True)
                )
                if b % m:
                    self.assertEqual(opt.optimum(32, m, b), opt.optimum(32, m, b - 1))
            expected = 7 * m if m < 3 else 8 * m
            self.assertEqual(opt.required(32, m, Fraction(199, 200)), expected)
            self.assertEqual(opt.required(32, m, Fraction(199, 200), True), 8 * m)
        self.assertEqual(opt.optimum(32, 4, 31), Fraction(16299, 16384))
        self.assertEqual(opt.optimum(32, 4, 32), Fraction(32683, 32768))
        self.assertEqual(opt.optimum(32, 2, 64), 1)
        for bad in ((0, 1, 0), (1, 0, 0), (4, 2, -1), (4, 2, 9), (True, 4, 4)):
            with self.assertRaises(ValueError):
                opt.optimum(*bad)


if __name__ == "__main__":
    unittest.main()
