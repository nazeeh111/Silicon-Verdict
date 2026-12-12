"""Verify the shared-reference grid independently of the prefix search."""
from copy import deepcopy
from itertools import product
import unittest

from . import relative, phase, grid_demo
from .reach import archived, contrasts, CORNERS


class ReferenceShift(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=archived()

    def test_sampling_and_deskew(self):
        # Four-ps samples can exceed a ten-ps delivery budget through
        # misalignment of the two ideal step edges with the sampling grid.
        s=grid_demo.settings("ff",[100,200])["scope"]
        coarse=dict(s,max_sample_ps=4)
        right=[]
        for q in range(101,109):
            a,b=phase.phase(grid_demo.waveform(q,4),coarse)
            right.append(max(q-a,b-q))
            c,d=phase.phase(grid_demo.waveform(q),s)
            self.assertLessEqual(max(q-c,d-q),s["max_error_ps"])
        self.assertGreater(max(right),s["max_error_ps"])

    def test_translation_invariance(self):
        data = deepcopy(self.data)
        for c,shift in zip(CORNERS,(22870,192000,-170012)):
            d=data["stages"]["area"]
            d["control"][c] += shift
            for choice in d["arms"].values():
                choice["t"][c]=[x+shift for x in choice["t"][c]]
        self.assertEqual(relative.checked(data,25,10,17),relative.checked(self.data,25,10,17))

    def test_finite_limit(self):
        row=relative.checked(self.data,25,10,17)
        self.assertEqual(row["min_points"],12)
        self.assertTrue(row["feasible"])
        bad=relative.checked(self.data,25,10,18)
        self.assertFalse(bad["feasible"])
        # The fast additive trial gives a simple obstruction even before
        # considering other lanes. Integer endpoints must be >20 ps apart.
        d=self.data["stages"]["area"]
        x=d["arms"]["add_draw"]["t"]["ff"]
        base=d["control"]["ff"]
        self.assertLess(x[2], x[0])
        interior = [v for v in range(2048) if x[2]+53000 < base+v*1000 < x[0]-53000]
        self.assertEqual((min(interior),max(interior)),(339,359))
        self.assertLessEqual(max(interior)-min(interior),20)

    def test_direct_substitution(self):
        margin=35000
        for a in (0,5,10,15,17):
            xs=relative.checked(self.data,25,10,a)["grid_ps"]
            for c,k,rep,f,s in contrasts(self.data,CORNERS):
                ref = self.data["stages"]["area"]["control"][c]
                for err in range(-a,a+1):
                    levels = [ref+1000*(x+err) for x in xs]
                    self.assertGreater(min(levels),ref+margin)
                    self.assertLess(min(levels),f-margin)
                    self.assertGreater(max(levels),s+margin)
                    self.assertTrue(any(f+margin<i<j<s-margin and j-i>20000
                                        for i,j in product(levels,repeat=2)))


if __name__=="__main__":
    unittest.main()
