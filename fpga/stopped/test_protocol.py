"""A correct observation can report a wrong byte. Test both independently."""

import unittest
from dataclasses import replace

from . import protocol as p


class Session(unittest.TestCase):
    def test_requests(self):
        for mode in p.MODES:
            groups = set()
            for tx in p.fw.requests(mode):
                groups.add(p.fw.decode(mode, tx)[2])
                stages = p.expected(mode, tx)
                last = stages[-1][1]
                self.assertEqual(last, p.fw.reply(mode, tx)[11:27])
                self.assertEqual(len(stages), 4 + int(tx[4] != 255))
                self.assertEqual([s[1][-1] for s in stages[:2]], [160, 168])
                self.assertEqual(stages[-2][1][-1], 160)
                for item, _ in stages:
                    for action in (p.ARM, p.SEAL):
                        frame = item.request(action)
                        self.assertEqual(p.crc8(frame), 0)
                        self.assertEqual(frame, p.fw.protect(frame[:-1]))
            self.assertEqual(groups, set(range(4)))

    def test_full_sequence(self):
        for mode in p.MODES:
            prev = None
            for _, step, _, ack, _, reply, _ in p.vectors(mode, "short"):
                window, empty = step.inspect(p.ARM, ack, prev)
                self.assertEqual(empty, bytes(16))
                prev, obs = step.inspect(p.SEAL, reply, window)
                self.assertEqual(len(obs), 16)
            self.assertEqual(len(list(p.trials(mode, "all"))), 1031)

    def test_reset_epoch(self):
        reset = p.Step("four", 0, 0, 0, 1)
        for phase in p.CYCLE:
            for t in (0, 1, 3, 7, 15, 31, 63, 127):
                for mark in (0, 1, 3, 7, 15, 17, 19, 23, 31):
                    after = reset.counts(phase, t, mark)
                    self.assertEqual(after[1], 0)
                    self.assertNotEqual(mark >> 4, after[2] >> 4)
                    self.assertEqual(after[2] & 15, 1)
        aliased = bytes.fromhex(
            "6bb7c400000001070f03005a000000000000000000000000000000a0de"
        )
        self.assertEqual(p.crc8(aliased), 0)
        with self.assertRaises(ValueError):
            reset.inspect(p.SEAL, aliased, (7, 3, 17))

    def test_reject_forged_result(self):
        first = next(p.vectors("exchange4", "pins"))
        _, step, _, ack, _, reply, _ = first
        key = step.inspect(p.ARM, ack, None)[0]
        for i in range(12):
            message = bytearray(reply)
            message[i] ^= 1
            with self.assertRaises(ValueError):
                step.inspect(p.SEAL, p.protect(message[:28]), key)
        for bogus in (reply[:28], reply + b".", bytes(29), ack):
            with self.assertRaises(ValueError):
                step.inspect(p.SEAL, bogus, key)
        with self.assertRaises(ValueError):
            replace(step, layout="four").inspect(p.SEAL, reply, key)
        with self.assertRaises(ValueError):
            step.inspect(p.SEAL, reply, None)

    def test_an_arithmetic_failure_remains_visible(self):
        trial = list(p.vectors("four", "pins"))[3]
        _, step, _, ack, _, reply, _ = trial
        self.assertEqual(step.op, 47)
        prior = (ack[7], ack[9] & 127, ((ack[9] & 128) >> 3) | (ack[11] & 15))
        altered = bytearray(reply)
        altered[18] ^= 2
        damaged = p.protect(altered[:28])
        final, data = step.inspect(p.SEAL, damaged, prior)
        self.assertEqual(data[6], reply[18] ^ 2)
        self.assertEqual(final, step.counts(*prior))

    def test_illegal_fields(self):
        for op, n in ((0, 0), (32, 4), (49, 1), (255, 1), (31, 2)):
            with self.assertRaises(ValueError):
                p.Step("four", 0, op, 0, n)
        with self.assertRaises(ValueError):
            p.Step("four", 0, 32, 0, True)
        with self.assertRaises(ValueError):
            p.Step("four", 0, 32, 0, 2).counts(0, 31, 1)


if __name__ == "__main__":
    unittest.main()
