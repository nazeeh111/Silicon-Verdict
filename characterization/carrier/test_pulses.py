"""Pulse precision and independent sheets. No ngspice or hardware required."""

import re
import unittest

from . import delivery, drive


class PulseRule(unittest.TestCase):
    def test_edges(self):
        for c, p in drive.moment.PREDICT.items():
            program = drive.source_wave(p)
            line = drive.cone.drive(0, "pad", "inputpin", program, drive.ref.IO[c], 150)
            times = list(map(float, re.findall(r"([0-9.]+)p ", line)))
            self.assertEqual(times[0], 0)
            for a, b, (t, _) in zip(times[1::2], times[2::2], program[1:], strict=True):
                self.assertEqual((a + b) / 2, t)
                self.assertEqual(b - a, 150)

    def test_missed_and_runt_pulses(self):
        def trace(mid, height, floor, third=False):
            def y(t):
                if 200 <= t < 350 or mid <= t < mid + 150:
                    return height
                if 350 <= t < mid:
                    return floor
                return int(third and 760 <= t < 820)

            return [[t * 1e-12, y(t)] for t in range(1001)]

        for args, code in [
            ((550, 1, 0), "pair"),
            ((570, 1, 0.35), "incomplete_swing"),
            ((550, 0.78, 0), "incomplete_swing"),
            ((550, 1, 0.7), "missing_or_extra"),
            ((550, 1, 0, True), "missing_or_extra"),
        ]:
            self.assertEqual(
                delivery.segment(trace(*args), 1, 1.0, 0, 1000)["status"], code
            )
