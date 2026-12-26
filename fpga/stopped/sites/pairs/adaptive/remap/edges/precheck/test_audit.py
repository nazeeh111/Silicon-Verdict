"""Regression checks using the four independent captured streams."""

import tempfile
import unittest
from pathlib import Path

from . import audit, drive


class Evidence(unittest.TestCase):
    def test_raw_counts(self):
        outcomes = [
            (12, 769, 1, 80),
            (17, 726, 2, 117),
            (10, 657, 1, 74),
            (14, 617, 1, 72),
        ]
        keys = ("pass", "arithmetic", "control", "both")
        for name, expected in zip(drive.IMAGES, outcomes, strict=True):
            _, raw, _, table = audit.observation(name)
            tally, aux = audit.classify(raw, table)
            self.assertEqual(tuple(tally[k] for k in keys), expected)
            self.assertEqual(len(raw), 296 * tally["transactions"])
            self.assertEqual(len(aux), expected[2])
            for flag in aux:
                self.assertEqual(flag["trial"], 1)
                self.assertEqual(flag["differences"], [[15, 161, 160]])

    def test_no_surplus_or_early_disagreement(self):
        _, raw, _, table = audit.observation("remap")
        with self.assertRaisesRegex(ValueError, "unused"):
            audit.classify(raw + b"x", table)
        with self.assertRaisesRegex(ValueError, "boundary"):
            audit.classify(raw[:-1], table)
        # Exercise a real multi-trial intervention. Alter its first reply
        # and recompute the CRC, keeping the old continuation in place.
        first = 0
        for item in table.splitlines():
            k, _, _, n, stop, _, _ = map(int, item.split(b","))
            if k > 0 and n > 1:
                altered = bytearray(raw)
                altered[first + 285] ^= 4
                end = first + 296
                altered[end - 29 : end] = drive.check.crc(altered[end - 29 : end - 1])
                with self.assertRaisesRegex(ValueError, "continued"):
                    audit.classify(altered, table)
                return
            first = stop
        self.fail("No multi-trial intervention")

    def test_swapped_or_truncated_capture(self):
        with tempfile.TemporaryDirectory() as name:
            base = Path(name)
            path = base / "original.xz"
            for record in ("exchanged", "original"):
                raw = (audit.RECORDS / (record + ".xz")).read_bytes()
                path.write_bytes(raw if record == "exchanged" else raw[:-1])
                with self.assertRaisesRegex(ValueError, "record identity"):
                    audit.observation("original", base)
