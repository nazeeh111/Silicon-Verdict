"""The serial packets are only a controller test, never ASIC timing data."""

import unittest

from firmware import offset as p

from . import build


class TestOffsetBoard(unittest.TestCase):
    def test_crc(self):
        self.assertEqual(p.crc8(b"123456789"), 0xF4)
        for mode in p.LAYOUTS:
            x = p.request(mode, 78, 205, 2, 15)
            f = p.expected(mode, x)
            for pos in range(8 * len(x)):
                changed = (int.from_bytes(x, "big") ^ (1 << pos)).to_bytes(
                    len(x), "big"
                )
                with self.assertRaises(ValueError):
                    p.parse(mode, changed)
            for pos in range(8 * len(f)):
                changed = (int.from_bytes(f, "big") ^ (1 << pos)).to_bytes(
                    len(f), "big"
                )
                with self.assertRaises(ValueError):
                    p.verify(mode, x, changed)
            for pos in range(22):
                changed = bytearray(f[:-1])
                changed[pos] ^= 1
                with self.assertRaises(ValueError):
                    p.verify(mode, x, p.protect(bytes(changed)))

    def test_frozen_example(self):
        # Exercise every selection bit on both physical assignments.
        for mode, d in p.LAYOUTS.items():
            self.assertEqual(d, 0xE4 + int(mode == "offsetswapwide"))
            for ctrl in range(256):
                cmd = p.request(mode, 5, 204, 2, ctrl)
                answer = p.expected(mode, cmd)
                got = p.verify(mode, cmd, answer)
                self.assertFalse(
                    got["device_identity_verified"] or got["timing_evidence"]
                )
                expected = 238 if ctrl & 64 else 3
                if ctrl & 128:
                    expected = 0 if ctrl & 64 else 255
                for lane, v in enumerate(got["q"]):
                    step = lane % 4 in (1, 2)
                    key = 2 * (lane >= 4) + int(step ^ (mode == "offsetswapwide"))
                    self.assertEqual(v, expected if ctrl & (1 << key) else 2)
                self.assertEqual(got["taps"], [0, 0] if ctrl & 64 else [255, 255])
                self.assertEqual(answer[19:22], bytes([2, 196, 180]))

    def test_missing_swapped_and_stale(self):
        for mode in p.LAYOUTS:
            manifest, pins = build.requests(mode)
            self.assertEqual((len(manifest), len(pins)), (194, 9))
            out = [p.expected(mode, b) for b in manifest]
            self.assertEqual(len(p.verify_run(mode, manifest, out)), 194)
            other = next(k for k in p.LAYOUTS if k != mode)
            for bad in (list(reversed(out)), out[1:], out + [out[-1]], out[:1] * 194):
                with self.assertRaises(ValueError):
                    p.verify_run(mode, manifest, bad)
            with self.assertRaises(ValueError):
                p.verify_run(mode, manifest[:1] * 2, out[:1] * 2)
            with self.assertRaises(ValueError):
                p.verify_run(other, manifest, out)
            for bad in (True, 256, -1, 1.5):
                with self.assertRaises(ValueError):
                    p.request(mode, 1, 2, 3, bad)

    def test_throughput_is_not_a_measurement(self):
        report = {
            "fmax": {"CLK": {"achieved": 17.1, "constraint": 12}},
            "utilization": {"ICESTORM_LC": {"available": 5280, "used": 2012}},
        }
        self.assertEqual(build.timing(report)["clock_mhz"], 12)
        report["fmax"]["CLK"]["achieved"] = 11.99
        with self.assertRaises(ValueError):
            build.timing(report)


if __name__ == "__main__":
    unittest.main()
