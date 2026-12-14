"""Synthetic state controls for command and crossing tests."""

import json
import unittest

from . import predict as p
from . import simulate as s


class Readout(unittest.TestCase):
    def test_commands(self):
        for c in json.loads(p.BASE.read_bytes())["trials"].values():
            pins, stop = s.command(c, 1800)
            self.assertEqual(stop, 81700)

            def byte(key, t, pins=pins):
                def bit(i):
                    return [v for a, v in pins[f"{key}[{i}]"] if a <= t][-1]

                return sum(bit(i) << i for i in range(8))

            times = [t for t, v in pins["clk"] if v]
            self.assertEqual(times, s.PRE + [73000, 74800])
            self.assertEqual(
                [byte("ui_in", t) for t in times], [0, *c["stimulus"], 0, 0, 0, 0]
            )
            self.assertEqual(
                [byte("uio_in", t) for t in times],
                [0, 32, 64, 96, 128, 176, 176, 208, 208],
            )
            for idx in c["lanes"]:
                k = f"lane_{idx}.sampled[7]"
                for f, v in [(False, c["old"]), (True, c["new"])]:
                    self.assertEqual(s.expected(k, c["stimulus"], f), v)
            self.assertEqual(s.expected("edges[3]", c["stimulus"], True), 1)
            self.assertEqual(s.expected("edges[7]", c["stimulus"], True), 0)

    def test_crossings(self):
        name = "lane_2.sampled[7]"
        meta = {
            "columns": [
                "clk",
                name + "/Q",
                name + "/CLK",
                name + "/D",
                "edges[3]/Q",
                "edges[3]/CLK",
            ],
            "launch_ps": 73000,
            "stop_ps": 84000,
            "step_ps": 8,
            "stimulus": [0, 0, 0, 2],
            "registers": [name, "edges[3]"],
            "targets": [name],
            "period_ps": "1800",
            "corner": "tt",
        }

        def level(t, edge):
            return min(1, max(0, (t - edge + 20) / 40))

        def pulse(t):
            return sum(level(t, a) - level(t, a + 900) for a in (73000, 74800))

        def create():
            return [
                [
                    t * 1e-12,
                    1.2 * pulse(t),
                    1.2 * level(t, 75100),
                    1.2 * pulse(t - 200),
                    1.2 * level(t, 74950),
                    1.2 * level(t, 75400),
                    1.2 * pulse(t - 190),
                ]
                for t in range(0, 84001, 8)
            ]

        d = create()
        good = s.review(d, meta)
        self.assertEqual(good["state"], "qualified")
        self.assertEqual(good["bits"], [1])
        self.assertAlmostEqual(good["signals"][0]["D_minus_capture_ps"], -50)
        for change in ("miss", "late", "clock", "glitch", "unknown"):
            q = [row.copy() for row in d]
            for row in q:
                t = row[0] * 1e12
                if change == "miss" and t > 76500:
                    row[5] = 0.0
                if change == "late" and t < 73000:
                    row[2] = 1.2
                if change == "clock" and t > 74700:
                    row[3] = 0
                if change == "glitch" and 76000 < t < 77000:
                    row[4] = 0.0
                if change == "unknown" and t > 78000:
                    row[2] = 0.6
            with self.subTest(change=change):
                self.assertEqual(s.review(q, meta)["state"], "unqualified")
        with self.assertRaisesRegex(ValueError, "truncated"):
            s.review(d[:-100], meta)


if __name__ == "__main__":
    unittest.main()
