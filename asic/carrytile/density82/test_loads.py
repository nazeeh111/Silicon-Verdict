"""Exercise the load count at the threshold on an exact fraction."""

import unittest

from . import loads


class Totals(unittest.TestCase):
    def test_threshold(self):
        loads.protocol()
        template = "net,bare,filler,difference,direction,data,arithmetic,bypass,bit31,taps,clocks\n"
        contents = (
            template
            + "a,1,10000001,10000000,higher,1,1,0,1,0,0\nb,20000000,20000001/2,-19999999/2,lower,1,0,1,0,0,0\nc,0,0,0,equal,0,0,0,0,1,1\n"
        )
        result = loads.census(contents.encode())
        self.assertEqual(result["data"]["at_least_0.01fF"], {"higher": 1})
        self.assertEqual(result["data"]["directions"], {"higher": 1, "lower": 1})
        with self.assertRaises(ValueError):
            loads.census(contents.replace("lower", "higher").encode())
        with self.assertRaises(ValueError):
            loads.census(contents.replace("b,20000000", "a,20000000").encode())
