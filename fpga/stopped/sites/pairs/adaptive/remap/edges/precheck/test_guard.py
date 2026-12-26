"""Independent witness, CRC, transaction and immediate-stop checks."""

import io
import unittest

from . import drive, readback


class Guard(unittest.TestCase):
    def test_every_count(self):
        for mode in drive.MODES:
            steps = drive.program_for(mode)
            for j, (_, _, value) in enumerate(steps):
                payload, status = readback.decode(mode, j, value)
                self.assertEqual((payload, status), (value[-17:-1], "pass"))
                self.assertEqual(value[17], (0, 7, 15, 31, 7, 15, 31, 7, 15)[j])
            reply = iter(steps)
            out = io.BytesIO()
            self.assertEqual(drive.play(mode, lambda _, it=reply: next(it)[2], out), 9)
            self.assertEqual(len(out.getvalue()), 9 * 296)

    def test_operator_must_stop(self):
        mode = "exchange4"
        steps = drive.program_for(mode)
        for j in range(9):
            for slots, decision in (
                ([6], "arithmetic"),
                ([5], "control"),
                ([5, 8], "both"),
            ):
                data = bytearray(steps[j][2])
                for k in slots:
                    data[279 + k] ^= 2
                data[-29:] = drive.check.crc(data[-29:-1])
                self.assertEqual(readback.decode(mode, j, data)[1], decision)
                sequence = iter([v[2] for v in steps[:j]] + [bytes(data)])
                out = io.BytesIO()
                n = drive.play(mode, lambda _, it=sequence: next(it), out)
                self.assertEqual(n, j + 1)
                self.assertEqual(len(out.getvalue()), 296 * n)
                self.assertIsNone(next(sequence, None))

    def test_damaged_counter(self):
        mode = "four"
        seq = drive.program_for(mode)
        data = bytearray(seq[1][2])
        data[17] = 15
        data[8:37] = drive.check.crc(data[8:36])
        with self.assertRaisesRegex(ValueError, "phase"):
            readback.decode(mode, 1, data)
        data = bytearray(seq[1][2])
        data[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "CRC"):
            readback.decode(mode, 1, data)
