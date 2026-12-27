"""Check the sharing rule on damaged signals and controls."""

import unittest

from . import pool


class Sharing(unittest.TestCase):
    def test_groups(self):
        groups = pool.classes()
        self.assertEqual(len(groups), 94)
        self.assertEqual(groups[0xFFFFFFFF], [32, 65, 98])
        self.assertIn(96, groups[0xBFFFFFFF])
        pool.targets()

    def test_one_pin(self):
        blob = bytes((5, 6, 7, 5, 9, 1, 2, 9, 6, 5, 4, 6))
        self.assertEqual(pool.compare(blob, 3, 32, [(24, 0)]), 24)
        for pos in (3, 7, 11):
            wrong = bytearray(blob)
            wrong[pos] ^= 128
            with self.assertRaisesRegex(ValueError, "difference"):
                pool.compare(wrong, 3, 32, [(24, 0)])
        with self.assertRaisesRegex(ValueError, "order"):
            pool.compare(blob, 3, 32, [(0, 24)])

    def test_replies(self):
        codes = list(range(16)) * 2
        banks = [bytes([k]) for k in codes]
        _, n = pool.assignment([[0], [0]], codes, banks)
        self.assertEqual(n, 1)
        banks[17] = b"x"
        with self.assertRaisesRegex(ValueError, "reply"):
            pool.assignment([[0], [0]], codes, banks)
