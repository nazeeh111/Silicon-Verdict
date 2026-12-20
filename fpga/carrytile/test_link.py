"""Exercise all six public layouts and retain counterexamples for invalid wire data."""

import unittest

from asic.carrytile import packets, stage
from firmware import tile_link as link

from . import build


class Wire(unittest.TestCase):
    def test_public_vectors(self):
        count = edges = 0
        for mode in stage.MODES:
            self.assertEqual(list(link.METHODS[mode]), stage.methods(mode))
            corpus, pins = build.requests(mode)
            rows = build.responses(mode, corpus)
            self.assertEqual(len(pins), 9)
            self.assertEqual(build.crosscheck(mode, rows), len(corpus) - 64)
            count += len(corpus)
            schedule = packets.load(mode)
            clocks = list(build.expected_clocks(mode, corpus))
            expected = sum(o["edges"] for o in schedule["transactions"])
            suffix = list(build.expected_clocks(mode, corpus[-64:]))
            self.assertEqual(len(clocks), 792 * 37 + expected + len(suffix))
            edges += expected
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                build.crosscheck(mode, rows[1:] + rows[:1])
        self.assertEqual(count, 6146)
        self.assertEqual(edges, 38486)

    def test_forged_valid_crc(self):
        mode = "carryfliptile"
        frame = link.request(mode, 54, 1, 42, 67, 0)
        expected = link.expected(mode, frame)
        self.assertEqual(
            link.verify_run(mode, [frame], [expected])[0]["mismatches"], []
        )
        for i, address in enumerate(link.READS, 19):
            data = bytearray(expected[:-1])
            data[i] ^= 4
            bad = link.protect(bytes(data))
            obs = link.inspect(mode, frame, bad)
            self.assertEqual(obs["mismatches"], [address])
            self.assertFalse(obs["hardware_verified"])
            with self.assertRaises(ValueError):
                link.verify_run(mode, [frame], [bad])
        with self.assertRaises(ValueError):
            link.verify_run(mode, [frame, frame], [expected, expected])

    def test_interchanged_frames(self):
        mode = "carrytile"
        frame = link.request(mode, 65432, 0, 0xFFFFFFFF, 0xFFFFFFFF, 1)
        reply = link.expected(mode, frame)
        self.assertEqual(reply[19:27], b"\xff" * 8)
        for trial in (frame, reply):
            for bit in range(8 * len(trial)):
                damaged = bytearray(trial)
                damaged[bit // 8] ^= 1 << (bit % 8)
                with self.assertRaises(ValueError):
                    if trial == frame:
                        link.parse(mode, bytes(damaged))
                    else:
                        link.inspect(mode, frame, bytes(damaged))
        for msg in (
            frame[:-1],
            frame + bytes(1),
            link.protect(frame[:16] + b"\x04" + frame[17:-1]),
        ):
            with self.assertRaises(ValueError):
                link.parse(mode, msg)
        for other in set(stage.MODES) - {mode}:
            with self.assertRaises(ValueError):
                link.parse(other, frame)
        for t in (True, -1, 65536, 1.0):
            with self.assertRaises(ValueError):
                link.request(mode, t, 0, 0, 0, 0)

    def test_rule_for_every_shared_byte(self):
        mode = "carryrace"
        for mask in range(16):
            y = sum(((mask >> k) & 1) << (8 * k) for k in range(4))
            for private in (True, False):
                frame = link.request(mode, 0, 0, 0, y, 1, private=private)
                body = link.bus(mode, frame)
                self.assertEqual(
                    len(body), 38 if private else 30 + 2 * mask.bit_count()
                )
                broadcasts = [k for k in body[::2] if 144 <= k <= 147]
                self.assertEqual(
                    broadcasts,
                    []
                    if private
                    else [144 + k for k in range(4) if not mask & (1 << k)],
                )
