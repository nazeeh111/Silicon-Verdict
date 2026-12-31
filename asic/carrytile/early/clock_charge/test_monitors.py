"""Test sensor bounds by literal enumeration on unfamiliar small systems."""

import itertools
import random
import unittest
from collections import Counter
from fractions import Fraction as Q

from . import monitors as m


def cost(row, target, degree, weight):
    # Literal improvement at private columns and a cap on shared ones.
    total = Q(0)
    for j, c in row.items():
        t = target.get(j, 0)
        if degree[j] == 1:
            total += abs(t) - abs(t - weight * c)
        else:
            total += min(abs(t), max(0, m.polarity(t) * weight * c))
    return total


def simple(pr, t):
    deg = Counter(j for row in pr.values() for j in row)
    return {
        k: max(
            cost(row, t, deg, w)
            for w in {Q(0)} | {Q(t.get(j, 0), v) for j, v in row.items()}
        )
        for k, row in pr.items()
    }


def sliced(t, a, b):
    """Exact vertex maximum on a box subject to two independent equations."""
    ans = Q(0)
    for x, y in itertools.combinations(range(len(t)), 2):
        den = a[x] * b[y] - a[y] * b[x]
        if not den:
            continue
        remaining = [j for j in range(len(t)) if j not in (x, y)]
        for tail in itertools.product((-1, 1), repeat=len(remaining)):
            v = dict(zip(remaining, tail, strict=True))
            left = -sum(a[j] * v[j] for j in remaining)
            right = -sum(b[j] * v[j] for j in remaining)
            v[x] = Q(left * b[y] - right * a[y], den)
            v[y] = Q(right * a[x] - left * b[x], den)
            if max(map(abs, v.values())) <= 1:
                ans = max(ans, sum(y * v[j] for j, y in enumerate(t)))
    return ans


class Proof(unittest.TestCase):
    def test_all_candidates_and_both_price_formulas(self):
        rng = random.Random(897230)
        for case in range(110):
            signals = range(rng.randint(1, 6))
            probes = range(rng.randint(1, 6))
            rows = {
                k: {j: w for j in signals if (w := rng.randint(-2, 2))} for k in probes
            }
            target = Counter()
            for row in rows.values():
                target.update(row)
            prices = m.gains(rows, target)
            self.assertEqual(prices, simple(rows, target))
            cache = m.compact_prices(rows, target)
            barrier = Q(rng.randint(0, 18), rng.choice((1, 2)))
            for n in range(1, len(rows) + 1):
                got = {tuple(sorted(xs)) for xs in m.exceptions(prices, n, barrier)}
                expect = set()
                for chosen in itertools.combinations(probes, n):
                    sub = {k: rows[k] for k in chosen}
                    sharper = sum(simple(sub, target).values())
                    upper = sum(prices[k] for k in chosen)
                    self.assertEqual(cache(chosen), sharper)
                    self.assertLessEqual(sharper, upper)
                    if upper > barrier:
                        expect.add(chosen)
                self.assertEqual(got, expect, case)

    def test_dual_exclusion_against_all_vertices(self):
        rng = random.Random(600023)
        for case in range(100):
            size = rng.randrange(3, 7)
            # Two independent coordinates and unrestricted shared terms.
            a = [1, 0] + [rng.randrange(-3, 4) for _ in range(size - 2)]
            b = [0, -1] + [rng.randrange(-3, 4) for _ in range(size - 2)]
            t = [rng.randrange(-4, 5) for _ in range(size)]
            rows = {
                k: {i: v for i, v in enumerate(vec) if v}
                for k, vec in enumerate([a, b])
            }
            gain = sum(map(abs, t)) - sliced(t, a, b)
            limit = sum(m.gains(rows, dict(enumerate(t))).values())
            self.assertLessEqual(gain, limit, case)

    def test_candidate_seeds_are_not_proofs(self):
        # Image of a feasible box point is repaired exactly at two private
        # coordinates. Changing the rounded seed need not remain convincing.
        rows = {"p": {0: 2, 2: 3}, "q": {1: 5, 2: -1}}
        target = {0: 1, 1: 7, 2: 3, 3: -2}
        bad = m.exact_counter(rows, target, ("p", "q"), [0, 0, 0])
        good = m.exact_counter(rows, target, ("p", "q"), [0, 0, m.STEP // 2])
        self.assertEqual(bad, 2)
        self.assertGreater(good, bad)
        with self.assertRaisesRegex(ValueError, "magnitude"):
            m.exact_counter(rows, target, tuple(rows), [0, 0, 3 * m.STEP])
        with self.assertRaisesRegex(ValueError, "multipliers"):
            m.residual(rows, target, ("p", "q"), [1.0, 2.0])
        self.assertEqual(m.residual(rows, target, ("p", "q"), [m.STEP, 0]), 10)

    def test_coefficient_rescaling(self):
        unit, base, rows = m.integers(Q(-2, 5), {"clk": {0: Q(1, 13), 1: Q(-2, 9)}})
        self.assertEqual(unit, 585)
        self.assertEqual(base, -234)
        self.assertEqual(rows, {"clk": {0: 45, 1: -130}})


if __name__ == "__main__":
    unittest.main()
