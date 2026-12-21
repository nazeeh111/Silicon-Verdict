"""Exercise observation and classification logic without a solver or device."""

import copy
import unittest

from . import circuit as c
from . import metric as m


def waveform(k, dt=4):
    start, voltage = 1000, 1.2

    def point(t, trigger, initial):
        x = max(0, min(1, (t - trigger + 25) / 50))
        return voltage * ((1 - x) if initial else x)

    return [
        [
            t * 1e-12,
            point(t, start, 1),
            *(point(t, 3000 + 40 * j, m.sign(k, j)[0]) for j in c.BITS),
        ]
        for t in range(0, c.PERIOD["tt"] + 1, dt)
    ]


class Arrival(unittest.TestCase):
    def test_level(self):
        a = waveform(31)
        seen = m.reduce_trace(a, "tt", 31, "coarse")
        self.assertEqual(seen["trigger_fs"], 1000000)
        for bit in c.BITS:
            self.assertEqual(
                seen["endpoints"][str(bit)]["last_delay_fs"], (2000 + 40 * bit) * 1000
            )
        for edit in ("short", "wrong", "gap", "pulse", "missing", "bad_final"):
            b = copy.deepcopy(a)
            if edit == "short":
                b = b[:-3]
            if edit == "wrong":
                b[0][2] = 1.2
            if edit == "gap":
                b.pop(310)
            if edit == "pulse":
                b[77][1] = 0
            if edit == "missing":
                for row in b:
                    row[2] = 0
            if edit == "bad_final":
                b[-1][-1] = 1.2
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                m.reduce_trace(b, "tt", 31, "coarse")

    def test_repeat(self):
        a = waveform(32)
        a[400][3] = 1.1
        row = m.reduce_trace(a, "tt", 32, "coarse")["endpoints"]["30"]
        self.assertEqual(row["directions"], [1, 0, 1])
        self.assertFalse(row["monotone_threshold"])
        self.assertEqual(row["last_delay_fs"], 3200000)

    def test_paired_difference(self):
        values = {}
        for k in (31, 32):
            original = m.reduce_trace(waveform(k), "tt", k, "coarse")
            for v in c.VARIANTS:
                for grid in c.SOLVERS:
                    x = copy.deepcopy(original)
                    values[k, v, grid] = x
                    if v == "coupled":
                        x["endpoints"]["30"]["last_delay_fs"] += 6500
                        x["endpoints"]["31"]["last_delay_fs"] += (
                            3500 if grid == "fine" else 5000
                        )
        result = m.compare("carrytile", "tt", values)
        rows = result["rows"]
        self.assertEqual(rows[0]["direct_minus_neural"]["fine"]["change_fs"], 6500)
        self.assertEqual(rows[1]["lanes"]["31"]["classification"], "unresolved")
        self.assertEqual(rows[0]["lanes"]["30"]["classification"], "outside_band")
        self.assertEqual(rows[0]["lanes"]["29"]["classification"], "within_band")

    def test_commands(self):
        for j in range(8):
            self.assertEqual(c.value(f"uio_in[{j}]", None, 0, 0), (193 >> j) & 1)
            self.assertEqual(c.value(f"ui_in[{j}]", None, 0, 0), (173 >> j) & 1)
        for k in (31, 32):
            for variant in c.VARIANTS:
                a, q = c.operands(k, variant)
                for j in range(32):
                    self.assertEqual(c.value("", j, a, q), c.value("", 32 + j, a, q))
                    self.assertEqual(
                        c.value("", 256 + j, a, q), int(bool(a & (1 << j)))
                    )
        with self.assertRaises(ValueError):
            c.value("branch", 288, 0, 0)


if __name__ == "__main__":
    unittest.main()
