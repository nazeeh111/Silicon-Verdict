"""Brute force the interval program independently on tiny discrete domains."""
import itertools
import random
import unittest

from . import reach
from . import phase, toggle


def brute(n,h,req):
    for count in range(n+1):
        for xs in itertools.combinations(range(n),count):
            if all(b-a>=h for a,b in zip(xs,xs[1:])) and all(
                sum(a<=x<=b for x in xs)>=k for a,b,k in req):
                return count
    return None


class Reach(unittest.TestCase):
    def test_minimum(self):
        rng=random.Random(87)
        for n in range(1,10):
            windows=[(a,b,k) for a in range(n) for b in range(a,n) for k in (1,2)]
            for _ in range(250):
                h=rng.randint(1,5)
                req=rng.choices(windows,k=rng.randint(1,6))
                grid=reach.minimum(0,n-1,h,req)
                self.assertEqual(None if grid is None else len(grid),brute(n,h,req),
                                 (n,h,req))

    def test_strict_bounds(self):
        for v in (-2001,-2000,-1999,-1,0,1,1999,2000,2001):
            self.assertTrue(reach.above(v)*1000>v>reach.below(v)*1000)
            self.assertTrue((reach.above(v)-1)*1000<=v<=(reach.below(v)+1)*1000)
        # A single level between thresholds cannot make disjoint brackets.
        groups=[[(x,x,{i for i,c in enumerate((3,7)) if x<c})] for x in (0,5,10)]
        self.assertEqual(toggle.classify(phase._bracket(groups,0),phase._bracket(groups,1)),
                         "overlap")

    def test_actual_record(self):
        data=reach.archived()
        incompatible=reach.plan(data,reach.CORNERS,0,0)
        self.assertFalse(incompatible["feasible"])
        self.assertEqual(incompatible["control_ceiling_fs"],1826570)
        self.assertEqual(incompatible["first_target_fs"],1104698)
        for c in reach.CORNERS:
            p=reach.plan(data,(c,),25,10)
            self.assertTrue(p["feasible"],p)
            self.assertEqual(p["simulated_extreme_pairs"],32)
            cap=reach.capacity(data,(c,),25)
            self.assertGreaterEqual(cap,10)
            self.assertFalse(reach.plan(data,(c,),25,cap+1)["feasible"])
        self.assertFalse(reach.plan(data,("ff",),25,20)["feasible"])


if __name__=="__main__":
    unittest.main()
