"""Check the expected retained scans and deliberately malformed captures."""

import unittest

from bench.carrytile.targets.observe import force_one
from firmware.tile_capture import banks

from . import design
from . import vectors as V


class Transactions(unittest.TestCase):
    def test_held(self):
        doc = design.load()
        for index in (0, 2, 252, 254, 260, 262, 790):
            self.assertEqual(V.targets(doc, index), 0)
        for idx in (1, 3, 7, 253, 261, 791):
            for alt in (False, True):
                steps = list(V.program(doc, idx, alt))
                self.assertEqual(V.oracle(idx, steps), V.expected(idx, alt, doc))
                for pos in (0, 4, 10, 12, 20, 68, 69, 70, 123):
                    changed = steps.copy()
                    changed[pos] = steps[pos]._replace(op=steps[pos].op ^ 1)
                    with self.assertRaises(ValueError):
                        V.oracle(idx, changed)

    def test_bytes(self):
        doc = design.load()
        s = V.streams()
        i = 253
        for alt in (False, True):
            pos = 108 * (i + int(alt) * 792)
            pre, post = banks(s["banks.bin"][pos : pos + 108])
            other = V.expected(i, not alt, doc)
            self.assertEqual(
                int.from_bytes(pre[:4], "little")
                ^ int.from_bytes(other[0][:4], "little"),
                0xFFFFFFFF,
            )
            self.assertEqual(post[:8], other[1][:8])
            mask = V.targets(doc, i)
            for bit, raw in V.injections(pre, post, mask):
                outcome = force_one(raw, pre, post, bit)
                self.assertEqual(
                    outcome, bool((pre[bit // 8] ^ post[bit // 8]) >> (bit % 8) & 1)
                )
                wrong = bytearray(raw)
                wrong[-1] ^= 1
                with self.assertRaises(ValueError):
                    force_one(wrong, pre, post, bit)
        self.assertEqual(V.TESTS, 5760)
        self.assertEqual(V.ORDERS, 1584)
        self.assertEqual(V.FORCED, 622080)
        self.assertEqual(V.CLEAN, 171072)


if __name__ == "__main__":
    unittest.main()
