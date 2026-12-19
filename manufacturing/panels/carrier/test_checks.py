"""Test quantization, crossing shapes, minimum distance and control failures."""

import unittest

from . import check, coupon


class Checks(unittest.TestCase):
    def test_clearance(self):
        fixed = check.index([(3820, 1000, 4820, 2000)])
        check.spacing([(5240, 1000, 6240, 2000)], fixed)
        for x in (5239, 5010, 4820, 4200):
            with self.assertRaisesRegex(ValueError, "conductor clearance"):
                check.spacing([(x, 1000, x + 1000, 2000)], fixed)
        check.spacing([(0, 0, 1000, 1000), (1300, 1300, 2300, 2300)], {})
        with self.assertRaisesRegex(ValueError, "filler clearance"):
            check.spacing([(0, 0, 1000, 1000), (1295, 1295, 2295, 2295)], {})

    def test_clipping(self):
        self.assertEqual(check.intersection((-700, -300, 300, 700)), 210000)
        self.assertEqual(check.intersection((-1000, 500, 0, 1500)), 0)
        self.assertEqual(check.intersection((201920, 154580, 202920, 155580)), 64000)

    def test_wrong_footprints(self):
        with self.assertRaisesRegex(ValueError, "frame or exclusion"):
            check.classify([(500120, 650120, 501120, 651120)])
        with self.assertRaisesRegex(ValueError, "boost lattice"):
            check.classify([(500120, 500120, 501120, 501120)], True)
        with self.assertRaisesRegex(ValueError, "unexpected geometry"):
            check.classify([(500120, 500120, 501320, 501320)])
        with self.assertRaisesRegex(ValueError, "frame or exclusion"):
            check.classify([(-2000, 2000, -1000, 3000)])
        self.assertEqual(check.intersection(coupon.NEGATIVE), 0)
