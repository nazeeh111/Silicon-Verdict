"""Independent finite-set checks of the pulse-grid optimizer."""
import itertools
import json
from pathlib import Path
import unittest

from . import windows


def exact(ranges,step,radius):
    # Each nonempty intersection has a grid point immediately above one
    # of its lower endpoints. Dynamic programming covers the subsets.
    pts={((lo+radius)//step+1)*step for lo,hi in ranges}
    allsets={0:0}
    for p in sorted(pts):
        mask=sum(1<<i for i,(lo,hi) in enumerate(ranges) if lo+radius<p<hi-radius)
        for sub,cost in list(allsets.items()):
            allsets[mask|sub]=min(allsets.get(mask|sub,99),cost+1)
    return allsets.get(2**len(ranges)-1)


class Grid(unittest.TestCase):
    def test_certificates(self):
        panel=json.loads((windows.BASE/"windows.json").read_bytes())
        self.assertEqual(panel,windows.panel())
        for key,r in panel["layouts"].items():
            spans=r["ranges_fs"]
            for extra,steps in r["grids"].items():
                for step,solution in steps.items():
                    k=exact(list(spans.values()),1000*int(step),25000+int(extra)*1000)
                    self.assertEqual(k,solution.get("minimum"))
                    if k:
                        actual=solution["settings_ps"]
                        self.assertEqual(actual,sorted(set(actual)))
                        self.assertTrue(all(p%int(step)==0 for p in actual))
                        reserve=min(max(min(p*1000-a,b-p*1000) for p in actual) for a,b in spans.values())
                        self.assertEqual(reserve,solution["strict_radius_limit_fs"])
                        self.assertNotEqual(k,exact(list(spans.values()),1000*int(step),reserve))

    def test_boundaries(self):
        self.assertFalse(windows.solve({"x":(0,50000)})["feasible"])
        self.assertTrue(windows.solve({"x":(-1,50001)})["feasible"])
        self.assertEqual(windows.solve({"a":(0,4000),"b":(3000,6000)},0)["minimum"],2)
        self.assertRaises(ValueError,windows.solve,{"a":(0,4000)},-1)
        self.assertRaises(ValueError,windows.grid,{"a":(0,4000)},100,False)

    def test_check_hazard(self):
        counters=windows.read_monitor()
        self.assertEqual(len(counters),6)
        for view in counters["two"].values():
            self.assertGreater(view["third_fs"],view["second_fs"])
            self.assertTrue(view["third_is_static_limit"])


if __name__=="__main__":
    unittest.main()
