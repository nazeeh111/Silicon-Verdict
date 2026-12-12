"""Closed, open, negative, fractional and infeasible sliding windows."""
from itertools import combinations
import random
import unittest

from .certificate import cover, bound
from .design import solve


def brute(windows, span, spacing):
    """Examine all subsets and all cells of the continuous offset arrangement."""
    sites = range(-3,6)
    demand = set()
    for a,b,k in windows:
        cuts = sorted({-span,span} |
                     {1000*i-v for i in sites for v in (a,b) if abs(1000*i-v)<=span})
        for z in [2*v for v in cuts]+[x+y for x,y in zip(cuts,cuts[1:])]:
            support = frozenset(i for i in sites if 2*a+z<2000*i<2*b+z)
            demand.add((support,k))
    for n in range(len(sites)+1):
        for selected in combinations(sites,n):
            if any(b-a<spacing for a,b in zip(selected,selected[1:])):
                continue
            if all(sum(x in support for x in selected)>=k for support,k in demand):
                return n
    return None


class LevelProof(unittest.TestCase):
    def test_real_shifts(self):
        rng = random.Random(8213)
        possible = 0
        for _ in range(1000):
            h = rng.choice((1,2,3,4))
            d = rng.choice((0,1,499,500,801,1000))
            w = []
            for _ in range(rng.randint(1,4)):
                a,b = sorted(rng.sample(range(-6,11),2))
                w.append((500*a,500*b,rng.choice((1,2))))
            expected = brute(w,d,h)
            result = solve(w,d,h)
            self.assertEqual(None if not result else len(result["grid_ps"]),expected,(w,d,h))
            if expected:
                possible += 1
                cover(result["grid_ps"],w,d,h)
                self.assertEqual(expected,bound(result["lower_bound"],w,d,h))
        self.assertTrue(100<possible<900)

    def test_open_tie(self):
        # At z=0 both candidate levels land exactly on the open boundaries.
        window = [(0,1000,1)]
        with self.assertRaisesRegex(ValueError, "uncovered"):
            cover([0,1],window,1,1)
        self.assertIsNone(solve(window,1,1))

    def test_bogus_proofs(self):
        w = [(0,5000,2)]
        with self.assertRaisesRegex(ValueError, "backwards"):
            bound([["need",0,0],["need",0,0]],w,100,1)
        with self.assertRaisesRegex(ValueError, "witness"):
            bound([["need",0,101]],w,100,1)
        with self.assertRaisesRegex(ValueError, "spacing"):
            cover([1,2],w,10,2)


if __name__ == "__main__":
    unittest.main()
