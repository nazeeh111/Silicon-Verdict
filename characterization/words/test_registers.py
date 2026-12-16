"""Adversarial checks on real retained records, with no imported circuit oracle."""

import unittest
from copy import deepcopy

from . import registers as r


class Reader(unittest.TestCase):
    def setUp(self):
        data = r.read(r.BASE / "records/tt/b/word-summary.json")
        self.example = data["outcomes"]["refined"]["checkpoints"]

    def test_bad_reads(self):
        data = self.example["states"]
        word, err = r.unpack(data)
        self.assertEqual((word >> 80) & 0xFFFFFFFF, 0x1C0C0C1C)
        self.assertIn(92, err)
        for k, t in ((0, 0), (1, 1), (72, 3), (123, 2)):
            copy = deepcopy(data)
            copy[str(k)][t] ^= 1
            with self.assertRaises(ValueError):
                r.unpack(copy)
        for j in (0, 1, 9, 15, 112, 119, 120, 123):
            copy = deepcopy(data)
            for i in (2, 3):
                copy[str(j)][i] ^= 1
            with self.assertRaisesRegex(ValueError, "control"):
                r.unpack(copy)
        for fake in [None, False, True, 0.0, 2]:
            copy = deepcopy(data)
            copy["80"][2] = fake
            with self.assertRaisesRegex(ValueError, "unknown"):
                r.unpack(copy)

    def test_pulses(self):
        nets = self.example["nets"]
        self.assertEqual(r.clocks(nets, 1700, True), r.clocks(nets, 1700, False))
        for key in ("clk", "pad", "0", "83", "123"):
            copy = deepcopy(nets)
            copy[key]["rises_fs"].pop()
            with self.assertRaisesRegex(ValueError, "clock count"):
                r.clocks(copy, 1700, False)
        copy = deepcopy(nets)
        copy["pad"]["falls_fs"][-1] += 1
        with self.assertRaisesRegex(ValueError, "source"):
            r.clocks(copy, 1700, False)
        copy = deepcopy(nets)
        copy["1"]["rises_fs"][-1] = copy["1"]["falls_fs"][-1]
        with self.assertRaisesRegex(ValueError, "order"):
            r.clocks(copy, 1700, False)

    def test_incomplete(self):
        for bad in ({1: False}, {1: True}, {1: True, 3: False, 4: True}):
            with self.assertRaises(ValueError):
                r.bracket(bad)
        self.assertEqual(r.bracket({1: False, 7: True, 3: False}), [3, 7])
