"""Exhaust the small cases, then check wide words with a carry recurrence."""

import random
import unittest
from itertools import combinations

from . import balanced


def ripple(n, p, q, c):
    count = 0
    for i in range(n):
        first = ((p ^ q) >> i) & 1
        stored = (q >> i) & 1
        count += (first ^ stored ^ c) != stored
        c = int(first + stored + c >= 2)
    return count


class Balanced(unittest.TestCase):
    def test_brute_force(self):
        for n in range(1, 10):
            for p in range(1 << n):
                # Intentionally score even unbalanced candidates.
                scores = []
                for old in range(1 << n):
                    t = (p ^ old) + old
                    scores.append(
                        min(
                            (old ^ (v % (1 << n))).bit_count()
                            for v in (t, t + 1, 0, -1)
                        )
                    )
                q = balanced.construct(n, p)
                self.assertEqual(max(scores), balanced.optimum(n, p))
                self.assertEqual(scores[q], max(scores))
                self.assertEqual(scores[q ^ ((1 << n) - 1)], max(scores))

    def test_all_octets(self):
        census = balanced.octets()
        self.assertEqual(len(census), 24)
        self.assertEqual(
            [r["candidates"] for r in census],
            [22, 22, 20, 18, 12, 20, 20, 0, 17, 17, 16, 19, 10, 10, 0, 0] + [0] * 8,
        )
        self.assertEqual(sum(bool(r["opposed_bits"]) for r in census), 5)
        self.assertEqual(census[4]["opposed_bits"], [(4, 5), (6, 7)])
        for r in census:
            p = r["P"]
            selected = []
            for bits in combinations(range(8), 4):
                if r["stop"] not in bits:
                    q = sum(1 << bit for bit in bits)
                    if min(ripple(8, p, q, c) for c in (0, 1)) >= 4:
                        selected.append(q)
            self.assertEqual(len(selected), r["candidates"])
            for x, y in r["opposed_bits"]:
                self.assertTrue(all((q >> x ^ q >> y) & 1 for q in selected))

    def test_wide_slices(self):
        rng = random.Random(41481)
        for n in (10, 11, 12, 15, 16, 31, 32, 63, 64, 127, 128, 257, 1024, 2049):
            mask = (1 << n) - 1
            for p in [
                0,
                mask,
                1,
                mask - 1,
                mask // 3,
                mask ^ (1 << (n - 1)),
                mask ^ (1 << (n // 2)),
                mask - 3,
                mask ^ (1 << (n - 1)) ^ 1,
                *[rng.getrandbits(n) for _ in range(12)],
            ]:
                q = balanced.construct(n, p)
                self.assertTrue(0 <= q <= mask)
                for x in (q, mask ^ q):
                    result = (
                        ripple(n, p, x, 0),
                        ripple(n, p, x, 1),
                        x.bit_count(),
                        n - x.bit_count(),
                    )
                    self.assertEqual(result, balanced.distances(n, p, x))
                    self.assertEqual(min(result), balanced.optimum(n, p))

    def test_limits(self):
        with self.assertRaises(ValueError):
            balanced.check(56)
        for n, p in ((0, 0), (-1, 0), (3, 8), (4, -1), (8, 1.1), (True, 0), (1, False)):
            for f in (balanced.construct, balanced.optimum):
                with self.assertRaises(ValueError):
                    f(n, p)
        with self.assertRaises(ValueError):
            balanced.distances(8, 0, 256)
