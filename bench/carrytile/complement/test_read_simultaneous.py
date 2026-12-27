"""Small counterexamples for the independent pin reader."""

import random
import unittest

from . import read_simultaneous as replay


class PinReader(unittest.TestCase):
    def test_transpose(self):
        rng = random.Random(576)
        for n in (1, 2, 3, 4, 5, 7, 8, 9, 17, 127, 511, 512, 513, 1595, 1600, 1601):
            content = rng.randbytes(7 * n)
            checked = replay.transpose(content, n, 56)
            for j, sample in enumerate(checked):
                direct = sum(
                    1 << i for i in range(n) if content[i * 7 + j // 8] >> (j % 8) & 1
                )
                self.assertEqual(sample, direct)
        for size in (0, 15, 17):
            with self.assertRaisesRegex(ValueError, "bit matrix"):
                replay.transpose(bytes(size), 2, 64)

    def test_both_branches(self):
        # P=1. With Q=0, bypass exposes bits zero and one together
        # on a rising carry. Addition requires a second preload.
        rows = [(0, 0, 0, 1), (0, 0, None, 1)]
        v = replay.injections(rows, {0: [(0, 0, 1), (8, 2**32 - 1, 2**32 - 2)]})
        self.assertEqual((v["selected"], v["miss"], v["absent"]), (1, 1, 2))
        all_inputs = {0: [(0, 0, 1), (8, 1, 0)]}
        v = replay.injections(rows, all_inputs)
        self.assertEqual(v["selected"], 2)
        self.assertEqual(v["distinct_within_menu"], 2)

    def test_compare_path(self):
        self.assertEqual(replay.bits(3, 12, (15, 3, 16)), (True, True))
        self.assertEqual(replay.bits(3, 28, (15, 3, 16)), (True, False))
        self.assertEqual(replay.bits(7, 12, (15, 3, 16)), (False, True))

    def test_selected_cases(self):
        links, records, doc = replay.load()
        for (g, m), values in links.items():
            for label, bank in doc["representatives"].items():
                totals = replay.injections(values, replay.inputs(bank))
                self.assertEqual(totals, records[g + "/" + m]["injections"][label])


if __name__ == "__main__":
    unittest.main()
