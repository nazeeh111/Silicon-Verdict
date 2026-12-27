"""Adversarial protocol tests. No simulator or peripheral is required."""

import unittest
from itertools import product

from firmware import tile_link
from firmware.carryspan import protect

from . import build, endpoints
from . import protocol as wire


class Images(unittest.TestCase):
    def test_shared_e_marker_is_insufficient(self):
        """The published diagnostic leaves 1A equal in all four instruments."""
        tagged, matched, flipped, both = wire.LAYOUTS
        self.assertEqual(
            wire.request(matched, 0, 0, 0, 0, 1, 0x9F).hex(),
            "a5e90000000000000000000000000000019fadef",
        )
        for mode in wire.LAYOUTS:
            tx = wire.request(mode, 0, 0, 0, 0, 1, 0x9F)
            raw = wire.expected(mode, tx)
            self.assertEqual(raw[23:38].hex(), "0000000000000000a69f0000ad02e4")
            self.assertEqual(
                raw[19:23], bytes([255 if mode in (matched, both) else 0]) * 4
            )
            with self.assertRaises(ValueError):
                tile_link.parse(wire.order(mode), tx)
        # The request ID and reply CRC are correct, but the underlying
        # controller contains a different logic or method order.
        for real, fake, seq, change in [
            (tagged, matched, 0, [0, 1, 2, 3]),
            (flipped, both, 0, [0, 1, 2, 3]),
            (tagged, flipped, 4, [0, 4]),
            (matched, both, 5, [0, 4]),
        ]:
            tx = build.requests(real)[0][seq]
            rx = wire.expected(fake, wire.retag(tx, wire.LAYOUTS[fake]))
            forged = wire.retag(rx, wire.LAYOUTS[real])
            self.assertEqual(wire.inspect(real, tx, forged)["mismatches"], change)
            with self.assertRaisesRegex(ValueError, "register mismatch"):
                wire.verify_run(real, [tx], [forged])

    def test_integrity(self):
        for mode in wire.LAYOUTS:
            tx = wire.request(mode, 65535, 7, 9, 8, 0, 255)
            rx = wire.expected(mode, tx)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                wire.verify_run(mode, [tx, tx], [rx, rx])
            for frame in (tx, rx):
                for bit in range(len(frame) * 8):
                    corrupt = bytearray(frame)
                    corrupt[bit // 8] ^= 1 << (bit % 8)
                    with self.assertRaises(ValueError):
                        if frame == tx:
                            wire.inspect(mode, bytes(corrupt), rx)
                        else:
                            wire.inspect(mode, tx, bytes(corrupt))
            for pos, mask in ((0, 1), (1, 1), (16, 4)):
                corrupt = bytearray(tx[:-1])
                corrupt[pos] ^= mask
                with self.assertRaises(ValueError):
                    wire.parse(mode, protect(bytes(corrupt)))
            for seq in (-1, 65536, False, 1.0):
                with self.assertRaises(ValueError):
                    wire.request(mode, seq, 0, 0, 0, 0, 0)

    def test_all_settings_and_overflows(self):
        for mode, c, m in product(wire.LAYOUTS, range(2), range(256)):
            packet = wire.request(mode, 4, 4, 0xFFFFFFFF, 0xFFFFFFFE, c, m)
            raw = wire.expected(mode, packet)[19:-1]
            bit = c if m & 64 else 1 - c
            for index, enable in enumerate(tile_link.METHODS[wire.order(mode)]):
                q = (0xFFFFFFFF, 0xFFFFFFFE)[index]
                if not (m >> enable) & 1:
                    value = q
                elif m >= 128:
                    low = bit
                    if "matched" in mode and m & (16 << index):
                        low = 1 - bit
                    value = low * 0xFFFFFFFF
                else:
                    value = q + bit + 4 - 2**32
                self.assertEqual(
                    int.from_bytes(raw[4 * index : 4 * index + 4], "little"), value
                )
            self.assertEqual(raw[-2:], b"\x02\xe4")

    def test_specificity(self):
        self.assertEqual(build.FRAMES, 2409)
        for mode in wire.LAYOUTS:
            whole, pins = build.requests(mode)
            self.assertEqual(len(set(pins)), 9)
            self.assertEqual({x[17] for x in whole[-256:]}, set(range(256)))
            self.assertEqual(
                {len(wire.bus(mode, x)) // 2 + 22 for x in whole}, {37, 38, 41}
            )
            self.assertEqual(
                build.crosscheck(mode, build.responses(mode, whole)),
                174 if mode.endswith("tagged") else 4536,
            )


class TimingDirections(unittest.TestCase):
    def test_independent_aggregate(self):
        counts = []
        split = []
        for mode in wire.LAYOUTS:
            for info, commands in endpoints.schedule(mode):
                a, left, right, c, _ = commands[0]
                if left != right:
                    self.assertEqual(left ^ right, 1 << 31)
                    self.assertEqual((mode, c), ("carryfliptile-tagged", 1))
                    split.append(info["shortfall_fs"])
                self.assertGreaterEqual(info["byte_distance"], 3)
                counts.append(info["matched_bypass"])
                # Independent enumeration over x = (A+Q) mod 2^32.
                # Exactly 33 patterns of bits changed by a single increment.
                data = endpoints.table()[mode, info["corner"], c]
                losses = []
                for stop in range(33):
                    x = (1 << stop) - 1
                    costs = []
                    for lane in data:
                        legal = [
                            v
                            for v, j, d in lane
                            if ((x + c) >> j) & 1 == d and ((x + 1 - c) >> j) & 1 != d
                        ]
                        if legal:
                            costs.append(max(lane)[0] - max(legal))
                    if len(costs) == 2:
                        losses.append(max(costs))
                self.assertEqual(min(losses), info["shortfall_fs"])
                for q, (_, j, d) in zip((left, right), info["peaks"], strict=True):
                    self.assertEqual(((a + q + c) >> j) & 1, d)
                    self.assertNotEqual(((a + q + 1 - c) >> j) & 1, d)
                    self.assertEqual((q >> j) & 1, d)
        self.assertEqual(split, [78224, 458101, 721187])
        self.assertEqual((sum(counts), len(counts)), (18, 24))
