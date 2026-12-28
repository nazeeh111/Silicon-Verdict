"""Independent tests for the offline serial experiment."""

import itertools
import unittest

from asic.carrytile.encoded import identity, pins
from firmware.carryspan import protect
from fpga.dualpol import protocol as eproto

from . import build
from . import protocol as wire


class Controller(unittest.TestCase):
    def test_all_identifiers_and_crc(self):
        self.assertEqual(len(set(wire.LAYOUTS.values())), 6)
        for key in wire.LAYOUTS:
            tx = wire.request(key, 13, identity.A, identity.Q, identity.Q, 0, 1)
            rx = wire.expected(key, tx)
            self.assertEqual(rx[35:38], b"\xad\x02\xf4")
            self.assertEqual(
                identity.identify(int.from_bytes(rx[19:27], "little"), 1), key
            )
            for wrong in wire.LAYOUTS:
                if key != wrong:
                    with self.assertRaises(ValueError):
                        wire.parse(wrong, tx)
            for old in eproto.LAYOUTS:
                with self.assertRaises(ValueError):
                    eproto.parse(old, tx)
            for cut in (tx[:-1], tx + b"\0", tx[:10] + bytes([tx[10] ^ 1]) + tx[11:]):
                with self.assertRaises(ValueError):
                    wire.parse(key, cut)
            with self.assertRaises(ValueError):
                wire.verify_run(key, [tx, tx], [rx, rx])
            for i, address in enumerate(wire.READS):
                broken = bytearray(rx)
                broken[19 + i] ^= 1
                with self.assertRaises(ValueError):
                    wire.inspect(key, tx, bytes(broken))
                valid = protect(bytes(broken[:-1]))
                self.assertEqual(wire.inspect(key, tx, valid), [address])
                with self.assertRaises(ValueError):
                    wire.verify_run(key, [tx], [valid])

    def test_logical_operands_and_held_controls(self):
        for mode in wire.LAYOUTS:
            base, width = wire.decode(mode)
            a, q, c = 0x0627DEAF, 0x3EFE427A, 1
            for control in range(256):
                loaded = [
                    q if control & (4 << i) else q ^ (2**width - 1) for i in (0, 1)
                ]
                tx = wire.request(mode, control, a, *loaded, c, control)
                self.assertEqual(
                    wire.parse(mode, tx), (control, a, *loaded, c, control, 173, True)
                )
                body = wire.expected(mode, tx)[19:-1]
                carry = int(bool(control & 64))
                for i in (0, 1):
                    method = i if base == "carrytile" else 1 - i
                    result = int.from_bytes(body[4 * i : 4 * i + 4], "little")
                    if not control & (1 << method):
                        self.assertEqual(result, loaded[i])
                    elif control & 128:
                        bit = (carry + ((control >> (4 + i)) & 1)) % 2
                        self.assertEqual(result, int(str(bit) * 32, 2))
                    else:
                        self.assertEqual(result, (a + q + carry) % 4294967296)
                self.assertEqual(body[17:], bytes([2, 244]))

    def test_full_schedules_agree_with_stopped_model(self):
        for mode in ("carrytile-8", "carryfliptile-8"):
            packets, subset = build.requests(mode)
            self.assertEqual(len(packets), 2074)
            self.assertEqual(len(subset), 9)
            rows = build.responses(mode, packets)
            self.assertEqual(build.independent(mode, rows), 1816)
            self.assertEqual(len(build.sources(mode)["bus.txt"].splitlines()), 84650)
            root = pins.RECORDS / mode
            raw = pins.readback(root / "mapped.bin.z", 1816 * 324)
            for i in range(1816):
                bank = raw[324 * i + 54 : 324 * i + 81]
                resp = bytes.fromhex(rows[i + 2][1])[19:-1]
                self.assertEqual(bank[25], 0)
                self.assertEqual(resp[-2], 2)
                self.assertEqual(
                    resp[:17] + resp[-1:], bank[:8] + bank[16:25] + bank[26:27]
                )
            with self.assertRaises(ValueError):
                build.independent(mode, rows[1:])
            other = list(rows)
            other[0], other[1] = other[1], other[0]
            with self.assertRaises(ValueError):
                build.independent(mode, other)

    def test_bad_control_or_request_echo(self):
        key = "carrytile-8"
        tx = wire.request(key, 2, 8, 9, 10, 1, 3)
        for field, x in itertools.product((0, 1, 16), (4, 8)):
            broken = bytearray(tx)
            broken[field] ^= x
            with self.assertRaises(ValueError):
                wire.parse(key, protect(bytes(broken[:-1])))
        rx = wire.expected(key, tx)
        with self.assertRaises(ValueError):
            wire.inspect(key, wire.request(key, 3, 8, 9, 10, 1, 3), rx)


if __name__ == "__main__":
    unittest.main()
