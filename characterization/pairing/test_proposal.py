"""Independent small checks which require no waveform simulator."""
import unittest
from itertools import combinations
from collections import Counter
from .proposal import SLOTS, STYLES, counts, history, state, workload


class CarryChecks(unittest.TestCase):
    def test_truth_and_order(self):
        for s in STYLES:
            for key in SLOTS:
                a,b,k = map(int,key)
                self.assertEqual(bool(state(s,a,b,k)[-1]), bool(a*b + k*(a+b)))
                h = history(key,720)
                self.assertEqual(h[0],h[-1])
                self.assertEqual(h[1][0],int(key[1:]!="10"))
                self.assertEqual(h[1][1],int(key[1:]=="01"))

    def test_waveform_pairs(self):
        def pulses(t):
            k, x, y = map(int, t)
            return ((k,), (0, 1000+x*720, 1, 4000, 0), (1, 1000+y*720, 0, 4000, 1))
        self.assertEqual(set(workload(0))|set(workload(1)),set(SLOTS))
        for i,j in combinations(range(3),2):
            h = [Counter((p[i],p[j]) for p in map(pulses,workload(n))) for n in (0,1)]
            self.assertEqual(h[0],h[1])
            self.assertEqual(len(h[0]),4)

    def test_difference(self):
        for t in SLOTS:
            diff = tuple(x-y for x,y in zip(*(counts(s,t,720) for s in STYLES)))
            self.assertEqual(diff,(0,0, {"001":-1, "110":1}.get(t,0),0))
            for s in STYLES:
                self.assertEqual(counts(s,t,0),(0,0,0,0))
