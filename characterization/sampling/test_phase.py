"""Controls for exact phase intervals, zero-measure ties and the real CSV reader."""

import unittest
from fractions import Fraction as Q

from . import phase as p
from . import reader


def waveform(ramp=150, period=1532, spacing=700):
    points = [(0, 0)]
    for rise in (500, 500 + period):
        points.extend(
            [
                (rise - Q(ramp, 2), 0),
                (rise + Q(ramp, 2), 100),
                (rise + spacing - Q(ramp, 2), 100),
                (rise + spacing + Q(ramp, 2), 0),
            ]
        )
    return [(Q(x), Q(y)) for x, y in [*points, (period + 1800, 0)]]


class Envelope(unittest.TestCase):
    def test_clipping(self):
        data = waveform()
        result = p.clip(data, Q(52))
        self.assertEqual(result[0], (52, 0))
        self.assertEqual(p.Signal.read(result).period, 1532)
        self.assertEqual(p.clip(data, Q(500))[0], (500, 50))
        self.assertEqual(p.clip(data, data[1][0]), data[1:])

    def test_invalid_signal(self):
        for y in [49, 50, 51, 100, 115]:
            with self.assertRaises(p.ShapeError):
                p.Signal.read(
                    [(Q(0), Q(0)), (Q(55), Q(y)), (Q(100), Q(0)), *waveform()[1:]]
                )
        with self.assertRaisesRegex(p.ShapeError, "flat"):
            p.Signal.read(
                [*waveform()[:2], (Q(480), Q(50)), (Q(500), Q(50)), *waveform()[2:]]
            )
        with self.assertRaisesRegex(ValueError, "sample order"):
            p.Signal.read(waveform() + [waveform()[-1]])

    def test_necessary_not_sufficient(self):
        p.verify_plan()
        trace = p.Signal.read(waveform())
        self.assertEqual(trace, p.Signal.restore(trace.record()))
        self.assertEqual(trace.period, 1532)
        for rate in p.RATES:
            report = p.analyze(trace, rate, 1532)
            self.assertEqual(sum(Q(x) for x in report["mass"].values()), 1)
            if rate in (16, 32, 40):
                self.assertFalse(report["all_inside"])
                self.assertNotIn("inside", report["mass"])
            for lo, hi in report["intervals_ps"]:
                self.assertLessEqual(Q(lo), 1532)
                self.assertGreaterEqual(Q(hi), 1532)
                self.assertGreaterEqual(Q(hi) - Q(lo), 2 * (Q(1000, rate) + 2))
        self.assertFalse(p.analyze(trace, 64, 1532)["all_inside"])
        self.assertTrue(p.analyze(trace, 160, 1532)["all_inside"])

    def test_single_bad_phase(self):
        # 2% of the ramp is exactly one pitch. At just one phase two
        # consecutive samples hit the *closed* ambiguity band at its ends.
        pts = waveform(Q(625, 4), 1500)
        signal = p.Signal.read(pts)
        h = Q(25, 8)
        report = p.analyze(signal, 320, 1500)
        self.assertEqual(report["mass"], {"inside": "1"})
        self.assertFalse(report["all_valid"])
        self.assertFalse(report["all_inside"])
        self.assertEqual(report["knots"]["ambiguous"], 1)
        self.assertEqual(p.bracket(signal, h, h / 2), "ambiguous")
        for v in (-1, 1):
            self.assertIsInstance(p.bracket(signal, h, h / 2 + v * Q(1, 10**17)), tuple)
        self.assertFalse(reader.one(signal, pts, 1200, 1500, h, Q(1, 2)))

    def test_reader_agrees(self):
        for ramp in (100, 150, 200):
            pts = waveform(ramp)
            signal = p.Signal.read(pts)
            for rail in (1200, 3300):
                count, valid = reader.cross_check(signal, pts, rail, 1532)
                self.assertEqual(count, 16)
                self.assertGreater(valid, 0)
        trace = p.Signal.read(waveform(200))
        self.assertIn("ambiguous", p.analyze(trace, 320, 1532)["mass"])

    def test_plateau_and_sampling_seam(self):
        pts = waveform(150, 1532, 240)
        sig = p.Signal.read(pts)
        self.assertEqual(p.bracket(sig, Q(125, 2), Q(0)), "plateau")
        self.assertFalse(reader.one(sig, pts, 1200, 1532, Q(125, 2), Q(0)))
        for rate in p.RATES:
            h = Q(1000, rate)
            spans = list(p.cells(sig, h))
            self.assertEqual(spans[0], (0, 0))
            self.assertEqual(sum(length for _, length in spans), h)
            self.assertEqual(len({x for x, _ in spans}), len(spans))
            self.assertLess(spans[-1][0], h)


if __name__ == "__main__":
    unittest.main()
