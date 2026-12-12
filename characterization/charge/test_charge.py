import unittest
import random

from .model import u
from .state import transpose
from .run import add_bits,fj


class Checks(unittest.TestCase):
    def test_transpose(self):
        rng=random.Random(2026)
        for n,m in ((1,1),(2,3),(13,7),(67,128),(459,97)):
            x=[rng.getrandbits(m) for _ in range(n)]
            y=transpose(x,m)
            self.assertEqual(transpose(y,n),x)
            self.assertEqual(y,[sum(((v>>j)&1)<<k for k,v in enumerate(x)) for j in range(m)])

    def test_units(self):
        self.assertEqual(fj(u("1e-3")),1.44)
        self.assertEqual(fj(u("1"),2),720)
        x=[0]*4
        add_bits(x,11,7)
        add_bits(x,5,30)
        self.assertEqual(x,[37,7,30,7])
        with self.assertRaises(ValueError):
            u("-1")
        with self.assertRaises(ValueError):
            u("1e-16")


if __name__=="__main__":
    unittest.main()
