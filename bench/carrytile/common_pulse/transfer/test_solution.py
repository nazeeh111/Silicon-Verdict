"""Small-grid enumeration and hostile changes to the deposited results."""

import copy
from itertools import combinations, product
from random import Random
from unittest import TestCase

from . import verify
from .optimize import Coverage


def enumerate_grids(start, step, count, end, points=()):
    if len(points) == count:
        yield points
        return
    # No useful coordinate lies beyond end. Redundant levels may follow it.
    low = start if not points else points[-1] + step
    for x in range(low, max(end, low) + 1):
        yield from enumerate_grids(start, step, count, end, points + (x,))


def brute(windows, k, low, step, n):
    last = max([low] + [r for l, r, w in windows])

    def hit(xs):
        return sum(w for a, b, w in windows if len(set(xs) & set(range(a, b + 1))) >= k)

    free = min((-hit(grid), grid) for grid in enumerate_grids(low, step, n, last))
    uniform = min(
        (-hit(points), gap, points)
        for gap in range(step, max(last, step) + 1)
        for x in range(low, last + 1)
        for points in [tuple(x + j * gap for j in range(n))]
    )
    return (-free[0], free[1]), (-uniform[0], uniform[2])


class CoverageTests(TestCase):
    def compare(self, spans, k, low, step, n):
        p = Coverage(spans, k, low, step)
        actual = p.free(n), p.uniform(n)
        expected = brute(spans, k, low, step, n)
        self.assertEqual(actual, expected, (spans, k, low, step, n))

    def test_all_tiny(self):
        windows = [(i, j) for i in range(1, 5) for j in range(i, 5)]
        cases = 0
        for size in range(4):
            for base in combinations(windows, size):
                spans = [(a, b, 1 << j) for j, (a, b) in enumerate(base)]
                for k, s, length in product((1, 2), (1, 2, 3), (2, 3, 4)):
                    self.compare(spans, k, 1, s, length)
                    cases += 1
        self.assertEqual(cases, 3168)

    def test_variable_width_weights_and_ties(self):
        rng = Random(418923)
        for _ in range(220):
            low = rng.randint(1, 3)
            windows = [
                (*sorted((rng.randint(low, 10), rng.randint(low, 10))), rng.choice([1, 2, 2**65]))
                for i in range(rng.randrange(9))
            ]
            self.compare(windows, rng.randint(1, 2), low, rng.randint(1, 4), rng.randint(2, 6))

    def test_no_repeated_credit(self):
        p = Coverage([(2, 100, 7), (2, 100, 10), (41, 55, 2)], 2, 1, 3)
        self.assertEqual(p.free(4), (19, (1, 4, 41, 44)))
        self.assertEqual(p.score((2, 5, 9, 40, 43, 55, 85)), 19)
        with self.assertRaises(ValueError):
            p.score((2, 4))
        with self.assertRaises(ValueError):
            Coverage([(1, 1, 0)], 1, 1, 1)

    def test_both_ends_inclusive(self):
        p = Coverage([(12, 19, 8), (13, 19, 20)], 2, 1, 7)
        self.assertEqual(p.free(2), (8, (12, 19)))
        self.assertEqual(p.uniform(2), (8, (12, 19)))

    def test_independent_tally(self):
        data = verify.read()
        jobs = list(verify.problems(data))
        self.assertEqual(len(jobs), 32)
        self.assertEqual(sum(len(job[-1]) for job in jobs), 56)
        for mutation in range(5):
            doc = copy.deepcopy(data)
            row = doc["frontier"][0]
            if mutation == 0:
                row["one"]["free"]["transfer"]["mass"] = "0"
            elif mutation == 1:
                row["both"]["uniform"]["levels_ps"][0] += 1
            elif mutation == 2:
                doc["prior_schedules"]["closed"]["losses"].pop()
            elif mutation == 3:
                doc["approved"] = True
            else:
                doc["changes"]["targeted"]["new_ranked"] = 12
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                list(verify.problems(doc))
