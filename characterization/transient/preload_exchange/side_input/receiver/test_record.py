"""Synthetic receiver and independent checks on the two-factor intervention."""

import unittest
from decimal import Decimal as D

from . import experiment as e
from . import record


class Reconstruction(unittest.TestCase):
    @staticmethod
    def shape(d):
        delta = D(d)
        return (
            [(D(-500000), D(1)), (-delta, D(1)), (delta, D(0)), (D(500000), D(0))],
            delta * 6 / 5,
            "donor",
        )

    def test_grid(self):
        pair = [self.shape(x) for x in (50000, 71000)]
        for key in e.SHAPES:
            points = e.drive(pair, key, D(1))
            mid, width = e.falling(points, D(1))
            self.assertEqual(mid, e.ORIGIN)
            self.assertEqual(width, pair[int(key[1])][1])
            self.assertEqual(points[0], (0, 1))
            self.assertEqual(points[-1], (e.STOP, 0))

    def test_ambiguity(self):
        with self.assertRaises(ValueError):
            e.falling([(0, D(1)), (2, D(0)), (3, D(1))], D(1))
        with self.assertRaises(ValueError):
            e.drive([self.shape(20000), self.shape(90000)], "01", D(1))

    def test_trace(self):
        points = [
            (D(0), D("1.2")),
            (D(1450000), D("1.2")),
            (D(1550000), D(0)),
            (D(3200000), D(0)),
        ]
        times = list(range(0, e.STOP + 1, 1000))
        volts = list(record.interpolate(points, times))

        def raw(ts):
            return "\n".join(f"{t}e-15 {v} {w}" for t, v, w in ts)

        good = [
            (t, v, D("1.2") - volts[max(0, j - 85)])
            for j, (t, v) in enumerate(zip(times, volts, strict=True))
        ]
        answer = record.inspect(raw(good), points, "tt", "one")
        self.assertEqual(answer["delay_fs"], 85000)
        self.assertEqual(answer["slew_fs"], 60000)
        for mutation in ("gap", "ramp", "reverse", "end", "supply"):
            alternative = good.copy()
            if mutation == "gap":
                alternative.pop(1700)
            if mutation == "ramp":
                alternative[1491] = (1491000, D("0.2"), D(0))
            if mutation == "reverse":
                alternative[1670] = (1670000, D(0), D(0))
            if mutation == "end":
                alternative.pop()
            if mutation == "supply":
                alternative[0] = (0, D("1.00"), D(0))
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                record.inspect(raw(alternative), points, "tt", "one")


if __name__ == "__main__":
    unittest.main()
