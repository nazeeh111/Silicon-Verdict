import json
import unittest
from itertools import pairwise

from firmware import mixed as m


class Commands(unittest.TestCase):
    def test_identity_and_addressing(self):
        stimuli = m.vectors()
        self.assertEqual(len(stimuli), 42)
        self.assertEqual(stimuli[2].hex(), "e602020fbaad09d06ef8ffbe")
        for mode in m.ASSIGNMENTS:
            outputs = m.states(mode, stimuli[2])
            self.assertEqual(
                [int.from_bytes(s[:2], "little") for s in outputs],
                [44474, 44475, 44630],
            )
            self.assertEqual([s[8] for s in outputs], [110, 46, 238])
            self.assertEqual(
                [s[14:] for s in outputs], [b"\x00\xa0", b"\xf8\xa1", b"\x08\xa3"]
            )
            for i, r in enumerate(stimuli):
                self.assertEqual(i, r[1])
                states = m.states(mode, r)
                self.assertEqual(len(states), r[2] + 1)
                if r[10] < 15:
                    self.assertEqual(states[0][r[10]], 90)
                for x, y in pairwise(states):

                    def word(i, state=x):
                        return int.from_bytes(state[2 * i : 2 * i + 2], "little")

                    for j, role in enumerate(m.ASSIGNMENTS[mode]):
                        enable = r[3] & (1 << role)
                        if j < 4:
                            expect = (
                                x[2 * j] * x[2 * j + 1] ^ word(6) if enable else word(j)
                            )
                            self.assertEqual(
                                int.from_bytes(y[2 * j : 2 * j + 2], "little"), expect
                            )
                        else:
                            value = x[4 + j]
                            self.assertEqual(
                                y[4 + j],
                                (37 * r[9] + 45 * value) % 256 if enable else value,
                            )
                    self.assertEqual(y[12:14], x[12:14])
                answer = m.response(mode, r)
                self.assertEqual(m.verify(mode, r, answer), states[-1])
            o = json.loads(m.LOCK.read_bytes())["commands"]
            for v, r in zip(o, [stimuli[2], *stimuli[19:27]], strict=True):
                rows = m.states(mode, r)
                self.assertEqual(
                    [int.from_bytes(s[:2], "little") for s in rows], v["product"]
                )
                self.assertEqual([s[8] for s in rows], v["filter"])

    def test_crc_and_wrong_mode(self):
        self.assertEqual(m.crc(b"123456789"), 244)
        req = m.vectors()[5]
        reply = m.response("mixed", req)
        self.assertRaises(ValueError, m.verify, "swapped", req, reply)
        for i in range(len(reply)):
            self.assertRaises(ValueError, m.verify, "mixed", req, reply[:i])
        for i in range(1, 27):
            damaged = bytearray(reply[:-1])
            damaged[i] ^= 1
            self.assertRaises(
                ValueError, m.verify, "mixed", req, m.protect(bytes(damaged))
            )
        for i in range(96):
            wrong = (int.from_bytes(req, "little") ^ (1 << i)).to_bytes(12, "little")
            self.assertRaises(ValueError, m.decode, wrong)

    def test_control_fault(self):
        r = m.vectors()[0]
        b = bytearray(m.response("mixed", r)[:-1])
        b[-1] |= 8
        self.assertRaisesRegex(
            ValueError,
            "repeated read failed",
            m.verify,
            "mixed",
            r,
            m.protect(bytes(b)),
        )
        for idx, illegal in ((2, 4), (3, 16), (10, 15), (10, 254)):
            data = bytearray(r[:-1])
            data[idx] = illegal
            self.assertRaises(ValueError, m.decode, m.protect(bytes(data)))
