"""Controls for the single retained-bit reader. Each data mutation must be detected."""

import unittest

from bench.carrytile import protocol

from . import drive, observe, stimulus


class Reader(unittest.TestCase):
    def test_force_and_release(self):
        before, after = stimulus.expected(253, "applied")
        altered = bytearray(after)
        altered[7] ^= 128
        data = observe.both(bytes(altered)) + observe.both(after)
        self.assertTrue(observe.force_one(data, before, after, 63))
        self.assertFalse(observe.force_one(observe.both(after) * 2, after, after, 63))
        for k in (0, 7, 16, 26, 27, 46, 53, 54, 57, 61, 76, 107):
            damaged = bytearray(data)
            damaged[k] ^= 128
            with self.subTest(k=k), self.assertRaises(ValueError):
                observe.force_one(bytes(damaged), before, after, 63)
        for bit in (31, 62, 64, -1):
            with self.subTest(bit=bit), self.assertRaises(ValueError):
                observe.force_one(data, before, after, bit)

    def test_masks_and_programs(self):
        tests, prior = stimulus.frozen()
        count = observations = 0
        for mode, i, mask in stimulus.transactions():
            count += 1
            observations += 2 * mask.bit_count()
            a, q = observe.choice(tests, prior, i, mode)
            self.assertEqual(stimulus.operands(i, mode), (a, q))
            steps = stimulus.program(i, mode)
            self.assertEqual(
                bytes(s.data for s in steps[3:11]),
                a.to_bytes(4, "little") + q.to_bytes(4, "little"),
            )
            self.assertEqual(
                [s.op for s in steps[3:11]], [148, 149, 150, 151, 144, 145, 146, 147]
            )
            self.assertEqual(
                steps[11:], protocol.tile_capture.sequence(protocol.TRIALS[i])[11:]
            )
            self.assertEqual(observe.truth(i, a, q)[:2], stimulus.expected(i, mode))
            for j in range(4):
                self.assertEqual(stimulus.operands(i - i % 4 + j, mode), (a, q))
            if mask:
                self.assertEqual(i % 4, 1)
        self.assertEqual((count, observations), (2376, 4320))

    def test_bad_maps(self):
        for invalid in (
            ["reg0"] * 64,
            ["x"],
            [f"f{j}" for j in range(63)] + ["missing.Q"],
        ):
            with self.assertRaises(ValueError):
                drive.terminals(invalid)
        for i, name in (
            (-1, "applied"),
            (True, "coupled"),
            (265, "unknown"),
            (792, "original"),
        ):
            with self.assertRaises(ValueError):
                stimulus.operands(i, name)


if __name__ == "__main__":
    unittest.main()
