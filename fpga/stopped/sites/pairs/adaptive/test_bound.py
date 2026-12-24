"""Direct controls on equality, support and changed responses."""

import unittest

from . import lower as d


class Bound(unittest.TestCase):
    def test_direct(self):
        self.assertEqual(d.verify(), {"four": 5, "exchange4": 4})

    def test_binary_requirement(self):
        zero = (bytes(d.N),) * 8
        one = (b"\1" * d.N,) * 8
        different = (*one[:-1], b"\2" + bytes(d.N - 1))
        with self.assertRaisesRegex(ValueError, "branching"):
            d.split_test([zero, one, different], (0, 1, 2))
        with self.assertRaisesRegex(ValueError, "distinguishability"):
            d.split_test([zero, one, one], (0, 1, 2))
        with self.assertRaisesRegex(ValueError, "distinguishability"):
            d.split_test([zero, one, one], (0, 1, 1))

    def test_image_specific(self):
        original = d.columns("four")
        other = d.columns("exchange4")
        self.assertEqual(d.healthy_bound(original), (8192, 16384, 16384))
        with self.assertRaises(ValueError):
            d.split_test(other, d.CASES["four"])
        with self.assertRaises(ValueError):
            d.split_test(original, d.CASES["exchange4"])

    def test_correlated_test(self):
        data = d.columns("four")
        data[299] = data[43]
        with self.assertRaisesRegex(ValueError, "overlapping"):
            d.healthy_bound(data)

    def test_alternate_alphabet(self):
        data = d.columns("four")
        # A different operand can change the returned values even when all
        # response equalities agree. The decoder must use the actual input.
        self.assertNotEqual(data[0][0][17], data[0][0][145])
        self.assertEqual(d.partition(data, 17), d.partition(data, 145))
        self.assertNotEqual(d.partition(data, 17), d.partition(data, 18))
