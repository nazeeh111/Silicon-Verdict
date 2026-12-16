import unittest

from asic.fourway import logic

from . import fourway as f


class Frames(unittest.TestCase):
    def test_controls(self):
        self.assertEqual(f.protect(b"123456789")[-1], 0xF4)
        for mode in f.POSITIONS:
            for tx in f.requests(mode):
                a, q, n, en, slot, value = f.decode(mode, tx)
                expected = logic.answer(mode, a, q, n, en)
                if slot != 255:
                    expected[slot] = logic.expected(mode, slot, a, value, n, en)
                self.assertEqual(f.verify(mode, tx, f.reply(mode, tx)), expected)
                commands = f.commands(mode, tx)
                self.assertEqual(commands[0], (31, q))
                self.assertEqual(commands[-(n + 1) :], [(48, a)] + [(32 + en, a)] * n)

    def test_all_overrides(self):
        for mode in f.POSITIONS:
            for n in range(4):
                for en in range(16):
                    for i in range(15):
                        value = (i * 31 + en) & 255
                        tx = f.packet(mode, i, 61, 0, n, en, i, value)
                        self.assertEqual(
                            f.reply(mode, tx)[11 + i],
                            logic.expected(mode, i, 61, value, n, en),
                        )

    def test_detect_errors(self):
        for m, other in [("four", "exchange4"), ("exchange4", "four")]:
            tx = f.requests(m)[6]
            rx = f.reply(m, tx)
            with self.assertRaises(ValueError):
                f.decode(other, tx)
            for body in (tx, rx):
                for bit in range(len(body) * 8):
                    broken = bytearray(body)
                    broken[bit // 8] ^= 1 << (bit % 8)
                    with self.assertRaises(ValueError):
                        if body == tx:
                            f.decode(m, bytes(broken))
                        else:
                            f.verify(m, tx, bytes(broken))
            for i in range(11, 27):
                broken = bytearray(rx[:-1])
                broken[i] ^= 8
                with self.assertRaises(ValueError):
                    f.verify(m, tx, f.protect(bytes(broken)))
            for z in [15, 16, 254, 256]:
                with self.assertRaises(ValueError):
                    f.packet(m, 0, 0, 0, slot=z)
