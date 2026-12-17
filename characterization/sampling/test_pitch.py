"""Exact inclusions, float crossover, artificial guard failures and pitch unions."""

import unittest
from fractions import Fraction as Q
from itertools import pairwise

from bench.trace import pair

from . import audit, pitch, reader, signals
from . import phase as p
from .test_phase import waveform


def measured(points, rail=1200):
    return p.Signal.read(points, csv_mv=rail)


class Reader(unittest.TestCase):
    def test_binary_boundary(self):
        pts = waveform(Q(625, 4) - Q(1, 10**14), 1500)
        h = Q(25, 8)
        ideal = p.Signal.read(pts)
        quantized = measured(pts)
        self.assertTrue(p.analyze(ideal, 320, 1500)["all_inside"])
        self.assertFalse(p.analyze(quantized, 320, 1500)["all_inside"])
        self.assertEqual(p.bracket(quantized, h, h / 2), "ambiguous")
        self.assertFalse(reader.one(quantized, pts, 1200, 1500, h, Q(1, 2)))
        for k, cut in p.thresholds(1200).items():
            self.assertEqual(float(cut * 12), k * 12)
            if k != 50:
                direction = 1 if k in (19, 51) else -1
                self.assertGreater((cut - k) * direction, 0)
                self.assertNotEqual(float((cut + Q(direction, 10**24)) * 12), 12 * k)

    def test_same_bracket_two_targets(self):
        pts = waveform()
        h = Q(25, 4)
        c = reader.Trace(pts, 1200, h, Q(0))
        terminal = signals.target("clk", "c", 1574)
        self.assertEqual(terminal, 1532)
        self.assertEqual(signals.target("pad", "c", 1574), 1574)
        self.assertEqual(signals.target("clk", "d", 5000), 5000)
        r = pair(c, reader.settings(h, 1200, 25), terminal)
        self.assertEqual((r.lower_ps, r.upper_ps), (1516.75, 1545.75))
        with self.assertRaisesRegex(ValueError, "period outside"):
            pair(c, reader.settings(h, 1200, 25), 1574)
        self.assertTrue(reader.one(measured(pts), pts, 1200, terminal, h, Q(0)))

    def test_closed_guard(self):
        pts = [(Q(0), Q(19)), (Q(20), Q(0)), *waveform()[1:]]
        pts.append((pts[-1][0] + 20, Q(19)))
        self.assertEqual(p.Signal.read(pts).period, 1532)
        self.assertTrue(reader.one(measured(pts), pts, 1200, 1532, Q(25, 4), Q(0)))

    def test_controls_withhold(self):
        def row(n):
            return {"all_valid": True, "best_ps": str(n), "worst_ps": str(n + 4)}

        choices = {
            k: [row(i), row(i + 2)] for k, i in zip("abcd", (12, 8, 2, 0), strict=True)
        }
        self.assertEqual(audit.direction(choices, "a", True)["status"], "better")
        self.assertEqual(audit.direction(choices, "b", True)["status"], "overlap")
        self.assertEqual(audit.direction(choices, "a", False)["status"], "withheld")
        choices["d"][1]["all_valid"] = False
        self.assertEqual(audit.direction(choices, "a", True)["status"], "withheld")


class Resolution(unittest.TestCase):
    def test_touch(self):
        b = pitch.Band
        parts = [b(0, 1, True, False), b(1, 3, False, False)]
        self.assertEqual(pitch.union(parts), parts)
        self.assertEqual(pitch.union([*parts, b(1, 1)]), [b(0, 3, True, False)])
        self.assertEqual(pitch.common([b(0, 1)], [b(1, 3)]), [b(1, 1)])
        self.assertEqual(pitch.common([b(0, 1)], [b(1, 3, False, True)]), [])
        self.assertEqual(b(Q(4), Q(5), True, False).rates(), b(200, 250, False, True))

    def test_necessary_average_and_all_phases(self):
        signal = p.Signal.read(waveform(150))
        self.assertIn("inside", p.analyze(signal, 64, 1532)["mass"])
        self.assertFalse(p.analyze(signal, 64, 1532)["all_inside"])

    def test_crossing_seams(self):
        for ramp, period, spacing in (
            (150, 1532, 700),
            (200, 1500, 690),
            (150, 1532, 250),
        ):
            signal = p.Signal.read(waveform(ramp, period, spacing))
            limits = pitch.Limits.signal(signal)
            bands = limits.permitted(period)
            # Probe every change of membership, including both sides. Include
            # the exact ambiguity-band endpoints and a grid of other pitches.
            points = {pitch.DOMAIN.lo, pitch.DOMAIN.hi}
            for edge in [limits.w, *[a for b in bands for a in (b.lo, b.hi)]]:
                points.update(edge + t for t in (-Q(1, 10**12), 0, Q(1, 10**12)))
            points.update(Q(1000, n) for n in p.RATES)
            points.update(Q(5 * i, 8) for i in range(5, 101, 2))
            for h in points:
                if h not in pitch.DOMAIN:
                    continue
                intervals = [p.bracket(signal, h, x) for x, _ in p.cells(signal, h)]
                ok = all(not isinstance(v, str) for v in intervals)
                window = limits.bracket(h)
                self.assertEqual(ok, window is not None)
                if ok:
                    self.assertEqual(
                        window,
                        (min(x for x, _ in intervals), max(y for _, y in intervals)),
                    )
                accepted = ok and all(p.distance(v, period)[1] <= 25 for v in intervals)
                self.assertEqual(accepted, pitch.contains(bands, h), (h, ramp, spacing))
            self.assertTrue(all(a.hi <= b.lo for a, b in pairwise(bands)))

    def test_pooling(self):
        families = [
            pitch.Limits.signal(p.Signal.read(waveform(ramp, k)))
            for k, ramp in ((1532, 150), (1536, 210))
        ]
        self.assertEqual(
            pitch.Limits.simultaneous(families).permitted(1532),
            pitch.common(*[item.permitted(1532) for item in families]),
        )
        self.assertEqual(families[0].permitted(1574), [])


if __name__ == "__main__":
    unittest.main()
