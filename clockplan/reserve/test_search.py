"""Cross-check both searches with literal deletion on small irregular panels."""

import random
import unittest
from itertools import combinations

from . import reserve as r


def exhaustive(jobs, available, cap, width, keep=()):
    # Do not use the planner's membership masks or dropout anchors. Slide the
    # left edge over every integral fs. All endpoints in these tests are integers.
    cache = {}

    def covered(points):
        if points not in cache:
            cache[points] = frozenset(
                name
                for name, (seq, _) in jobs.items()
                if all(set(points).intersection(range(a, b + 1)) for a, b in seq)
            )
        return cache[points]

    def mass(cases):
        return sum(jobs[name][1] for name in cases)

    optimum = {}
    for n in range(len(keep), cap + 1):
        for pts in combinations(available, n):
            if set(keep) - set(pts):
                continue
            whole = covered(pts)
            remaining = {
                covered(tuple(p for p in pts if p not in range(a, a + width + 1)))
                for a in range(min(available) - width, max(available) + 2)
            }
            a = mass(whole)
            b = min(map(mass, remaining))
            c = mass(whole.intersection(*remaining))
            for label, key in (
                ("ordinary", (a, b, c, -n)),
                ("survivors", (b, c, a, -n)),
                ("fixed", (c, b, a, -n)),
            ):
                if label not in optimum or key > optimum[label]:
                    optimum[label] = key
    return optimum


class Planning(unittest.TestCase):
    def check_both(self, jobs, menu, cap, width, keep):
        available = menu.values or tuple(range(menu.first, menu.last + 1, menu.step))
        forward, _, _ = r.search(jobs, menu, cap, width, keep)
        reverse, _ = r.reverse_bounds(jobs, menu, cap, width, keep)
        self.assertEqual(set(forward), set(range(len(keep), cap + 1)))
        self.assertEqual(forward.keys(), reverse.keys())
        for budget, row in forward.items():
            gold = exhaustive(jobs, available, budget, width, keep)
            self.assertEqual(set(row), set(gold))
            self.assertEqual(reverse[budget], gold)
            for policy, pts in row.items():
                self.assertLessEqual(len(pts), budget)
                self.assertEqual(pts, tuple(sorted(set(pts))))
                self.assertTrue(set(keep) <= set(pts) <= set(available))
                self.assertEqual(r.rank_of(jobs, pts, width, policy), gold[policy])

    def test_unseen_cases(self):
        rng = random.Random(5316227)
        for i in range(420):
            size = rng.randrange(1, 9)
            if i % 2:
                points = tuple(sorted(rng.sample(range(1, 25), size)))
                grid = r.Menu(points[0], points[-1], 1, points)
            else:
                start = rng.randrange(1, 5)
                step = rng.randrange(1, 5)
                end = start + (size - 1) * step + rng.randrange(step)
                points = tuple(range(start, end + 1, step))
                grid = r.Menu(start, end, step)
            cap = rng.randrange(0, min(5, size + 1) + 1)
            keep = tuple(
                sorted(rng.sample(points, rng.randrange(min(size, cap, 3) + 1)))
            )
            width = rng.choice([0, 1, 2, 4, rng.randrange(25)])
            cases = {}
            for j in range(rng.randrange(8)):
                row = tuple(
                    tuple(sorted(rng.choices(points, k=2)))
                    for _ in range(rng.randrange(1, 5))
                )
                cases[str(j)] = (row, rng.choice([1, 4, 11, 1 << 65]))
            with self.subTest(i=i, grid=grid, kept=keep, width=width):
                self.check_both(cases, grid, cap, width, keep)

    def test_guaranteed_quantity_may_protect_no_case(self):
        cases = {"left": (((1, 1),), 9), "right": (((8, 8),), 11)}
        self.assertEqual(r.replay(cases, (1, 8), 6)[0], (20, 9, 0))
        self.assertEqual(r.replay(cases, (1, 8), 7)[0], (20, 0, 0))
        for w in (0, 6, 7):
            self.check_both(cases, r.Menu(1, 8, 1), 2, w, ())

    def test_every_group_needs_a_surviving_hit(self):
        # The optimum uses interior requests to separate pairs by more than 2.
        cases = {"both": (((1, 5), (6, 10)), 7)}
        picks, _, _ = r.search(cases, r.Menu(1, 10, 1), 4, 2)
        self.assertEqual(picks[4]["fixed"], (1, 4, 6, 9))
        self.assertEqual(r.replay(cases, picks[3]["fixed"], 2)[0][2], 0)
        self.check_both(cases, r.Menu(1, 10, 1), 4, 2, ())

    def test_nonadjacent_band_edge_and_retained_preset(self):
        cases = {
            "abc": (((1, 9), (4, 10)), 5),
            "b": (((4, 4),), 8),
            "c": (((8, 10),), 2),
        }
        self.check_both(
            cases, r.Menu(1, 12, 1, (1, 3, 4, 5, 6, 7, 8, 9, 10, 12)), 4, 5, (4, 12)
        )
        self.check_both(cases, r.Menu(1, 12, 1), 4, 5, (4,))
        self.check_both({}, r.Menu(1, 12, 1), 4, 5, (6, 9))

    def test_invalid_and_incomplete_search(self):
        grid = r.Menu(1, 10, 3)
        jobs = {"one": (((1, 10),), 1)}
        for fn in (r.search, r.reverse_bounds):
            with self.assertRaisesRegex(ValueError, "limit"):
                fn(jobs, grid, 4, 2, limit=1)
            for cap, band, keep in (
                (-1, 0, ()),
                (4, -1, ()),
                (4, 1, (3,)),
                (0, 1, (1,)),
                (1, 1, (1, 1)),
                (True, 0, ()),
            ):
                with self.assertRaises(ValueError):
                    fn(jobs, grid, cap, band, keep)
            with self.assertRaises(ValueError):
                fn({"x": (((2, 3),), 3)}, grid, 2, 0)


if __name__ == "__main__":
    unittest.main()
