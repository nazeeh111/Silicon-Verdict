"""Independent readout checks, including errors with a valid new checksum."""

import unittest

from asic.carryspan import stage
from firmware import carryspan as wire
from fpga.carryspan import build


def damage(packet, index, bit):
    body = bytearray(packet)
    body[index] ^= 1 << bit
    return bytes(body)


class TestSerial(unittest.TestCase):
    def test_reference(self):
        # A=0, all Q=2^31-1, transition to carry 1. Token AD.
        request = bytes.fromhex("a5 e6 6c00 00000000" + " ffffff7f" * 4 + " 00 0f fe")
        response = bytes.fromhex(
            "5a e6 6c00 00000000"
            + " ffffff7f" * 4
            + " 00 0f"
            + " 00000080" * 4
            + " 00000000 a5 0f ffff ad 02 d4 0e"
        )
        self.assertEqual(wire.crc8(b"123456789"), 0xF4)
        self.assertEqual(wire.request("carryspan", 108, 0, [2**31 - 1] * 4, 0), request)
        record = wire.verify("carryspan", request, response)
        self.assertEqual(record["q"], [2**31] * 4)
        self.assertEqual(record["taps"], [255, 255])
        self.assertIs(record["device_identity_verified"], False)
        self.assertIs(record["timing_evidence"], False)
        with self.assertRaisesRegex(ValueError, "layout"):
            wire.parse("carryflipspan", request)

    def test_masks_and_lane_assignment(self):
        initial = [0xFFFFFFFE, 2, 8, 0xFF]
        for mode in wire.LAYOUTS:
            self.assertEqual(list(wire.ORDERS[mode]), stage.methods(mode))
            for ctrl in range(256):
                for carry in (0, 1):
                    req = wire.request(mode, 65535, 7, initial, carry, ctrl)
                    reply = wire.expected(mode, req)
                    now = carry ^ int(not ctrl & 64)
                    self.assertEqual(reply[46], 164 + 2 * carry + now)
                    self.assertEqual(reply[48:50], (65535 * now).to_bytes(2, "little"))
                    for lane, old in enumerate(initial):
                        which = lane if mode == "carryspan" else 3 - lane
                        value = old
                        if ctrl & (1 << which):
                            value = (-now if ctrl & 128 else 7 + old + now) % (1 << 32)
                        self.assertEqual(
                            reply[26 + 4 * lane : 30 + 4 * lane],
                            value.to_bytes(4, "little"),
                        )

    def test_corruption(self):
        for mode in wire.LAYOUTS:
            packet = wire.request(mode, 257, 10, [23, 33, 45, 55], 1)
            reply = wire.expected(mode, packet)
            for ix in range(len(packet)):
                for bit in range(8):
                    with self.assertRaises(ValueError):
                        wire.parse(mode, damage(packet, ix, bit))
            for ix in range(len(reply)):
                for bit in range(8):
                    with self.assertRaisesRegex(ValueError, "CRC"):
                        wire.verify(mode, packet, damage(reply, ix, bit))
                if ix < 53:
                    mistake = wire.protect(damage(reply, ix, 0)[:-1])
                    with self.assertRaisesRegex(
                        ValueError, "stale" if ix < 26 else f"register {ix - 26:02x} "
                    ):
                        wire.verify(mode, packet, mistake)
            with self.assertRaisesRegex(ValueError, "carry"):
                wire.parse(mode, wire.protect(damage(packet, 24, 1)[:-1]))

    def test_request_shape(self):
        for seq, word, qs, carry, setting in [
            (65536, 1, [0] * 4, 0, 15),
            (-1, 1, [0] * 4, 0, 15),
            (1, 2**32, [0] * 4, 0, 0),
            (1, 0, [0] * 3, 0, 15),
            (1, 0, [0, 1, -1, 0], 0, 15),
            (1, 0, [0] * 4, True, 15),
            (1, 0, [0] * 4, 0, 256),
        ]:
            with self.assertRaises(ValueError):
                wire.request("carryspan", seq, word, qs, carry, setting)

    def test_coverage_and_stale_replies(self):
        for mode in wire.LAYOUTS:
            commands, pins = build.requests(mode)
            rows = [wire.parse(mode, p) for p in commands]
            self.assertEqual([r[0] for r in rows], list(range(544)))
            self.assertEqual(
                {(a, q[0], c, s) for _, a, q, c, s in rows[:416]},
                {
                    (a, b, c, s)
                    for a, b in stage.stimuli()
                    for c in (0, 1)
                    for s in (15, 143)
                },
            )
            self.assertTrue(all(len(set(q)) == 4 for _, a, q, c, s in rows[416:]))
            self.assertEqual(len(set(pins)), 9)
            subset = [commands[0], commands[256]]
            answers = [wire.expected(mode, cmd) for cmd in subset]
            for req, rep in [
                (subset, answers[:1]),
                (subset, answers[::-1]),
                (subset[:1] * 2, answers[:1] * 2),
                ([], []),
            ]:
                with self.assertRaises(ValueError):
                    wire.verify_run(mode, req, rep)


if __name__ == "__main__":
    unittest.main()
