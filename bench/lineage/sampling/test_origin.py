"""Only relative timestamps can change the timing decision inside the supported window."""

import tempfile
import unittest
from decimal import Decimal, localcontext
from pathlib import Path

from bench.trace import Pair, pair
from manufacturing.records import digest

from . import traces, translation
from .bounds import PS, Reader


class ClockOrigin(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "raw.csv"
        sensor = Reader(250000, 2, 2)
        self.c = traces.settings(sensor, 17 * PS)
        self.raw = traces.samples(sensor, 270)
        self.assertEqual(digest(self.raw), translation.EXAMPLE)

    def test_period(self):
        for offset in ("0", *translation.OFFSETS):
            with self.subTest(offset=offset):
                self.path.write_bytes(translation.translate(self.raw, offset))
                self.assertEqual(pair(self.path, self.c, 1086), Pair(1069, 1091, None))
                with self.assertRaisesRegex(ValueError, "period outside"):
                    pair(self.path, {**self.c, "tolerance_ps": 16.99999999}, 1086)
                self.path.write_bytes(
                    translation.translate(self.raw, offset, "-0.0001")
                )
                with self.assertRaisesRegex(ValueError, "period outside"):
                    pair(self.path, self.c, 1086)
                p = pair(self.path, {**self.c, "tolerance_ps": 17.0005}, 1086)
                self.assertLessEqual(
                    Decimal.from_float(p.lower_ps), Decimal("1068.9999")
                )
                self.assertGreaterEqual(
                    Decimal.from_float(p.upper_ps), Decimal("1090.9999")
                )

    def test_plateau(self):
        # First high is from 8 through 536. Subtract u=3 for 525 ps.
        for shift in ("0", "8796093022208"):
            self.path.write_bytes(translation.translate(self.raw, shift))
            pair(self.path, {**self.c, "min_high_ps": 525}, 1086)
            with self.assertRaisesRegex(ValueError, "runt pulse"):
                pair(self.path, {**self.c, "min_high_ps": 525.00001}, 1086)
            with self.assertRaisesRegex(ValueError, "clock sample spacing"):
                pair(self.path, {**self.c, "max_sample_ps": 3.999999999}, 1086)

    def test_exact_reference(self):
        for x in ("1000.2", "8796093022208"):
            self.path.write_bytes(translation.translate(self.raw, x))
            pair(self.path, {**self.c, "reference_ps": 1068.9, "reference_u_ps": 0.1})
            with self.assertRaisesRegex(ValueError, "reference clock mismatch"):
                pair(
                    self.path,
                    {**self.c, "reference_ps": 1068.8999, "reference_u_ps": 0.1},
                )

    def test_window_or_failed_decimal(self):
        for shift in ("0.1234567890123456789", "1000.2"):
            self.path.write_bytes(translation.translate(self.raw, shift))
            with localcontext() as context:
                context.prec = 6
                self.assertEqual(pair(self.path, self.c, 1086), Pair(1069, 1091, None))
        for t in ("NaN", "1e1000000", "1e-120", "1.0.2", "-Infinity"):
            self.path.write_bytes(
                self.raw.replace(
                    b"0.000000000,0\n4.000000000,500",
                    t.encode() + b",0\n4.000000000,500",
                    1,
                )
            )
            self.assertNotEqual(self.path.read_bytes(), self.raw)
            with self.assertRaises(ValueError):
                pair(self.path, self.c, 1086)

    def test_integral(self):
        samples = self.raw.decode("ascii").splitlines()
        header = samples[0] + ",vdd_mv,current_ua"
        raw = (
            "\n".join(
                [header, *[f"{row},1000,{10 + n}" for n, row in enumerate(samples[1:])]]
            )
            + "\n"
        ).encode()
        cal = {**self.c, "u_mv": 1, "energy": {"start_ps": -220.25, "stop_ps": 1800.75}}
        plan = {"voltage_mv": 1000, "tolerance_mv": 10}
        values = []
        for z in ("0", *translation.OFFSETS):
            self.path.write_bytes(translation.translate(raw, z))
            values.append(pair(self.path, cal, 1086, plan))
        self.assertEqual(len(set(values)), 1)
        # Current increases from 10 uA at -540 ps at 0.25 uA per ps.
        avg = (4 + (-220.25 + 1800.75) / 2 + 540) / 4 + 10
        self.assertAlmostEqual(values[0].rail_pj, 2021 * avg / 1e6, places=11)


if __name__ == "__main__":
    unittest.main()
