"""Fault controls for the direct-clock monitor study. No ngspice calls."""

import unittest
from copy import deepcopy
from itertools import product

from . import decks, readout
from . import forecast as f


def example():
    item = decks.setting("exchange4", "w00534-3", "guard")
    item["end_ps"] = 27000
    want = readout.oracle(item)
    return item, want


def control():
    row, want = example()
    columns = ["clk", "current"] + [
        f"{j}_{n}" for j in range(124) for n in ("CLK", "Q")
    ]
    data = []
    schedule = [*decks.PRE, decks.LAUNCH, 23500]
    for t in range(0, 27001, 5):
        active = max((j for j, e in enumerate(schedule) if t >= e), default=0)
        state = want[("reset", "load", "write", "arm", "launch", "final")[active]]
        pulse = (
            0.6
            if t in (schedule[active], schedule[active] + 1000)
            else 1.2 * int(schedule[active] < t < schedule[active] + 1000)
        )
        values = [t * 1e-12, pulse, -0.001] + [
            v for b in state for v in (pulse, 1.2 * b)
        ]
        data.append(values)
    return data, columns, row


class Check(unittest.TestCase):
    def test_train_optimizer(self):
        for labels in product((True, False), repeat=4):
            data = list(zip((249996, 249999, 250001, 250003), labels, strict=True))
            best = min(
                range(249990, 250011),
                key=lambda x: (sum((d <= x) != b for d, b in data), abs(x - 250000), x),
            )
            self.assertEqual(f.train(data)["offset_fs"], best)

    def test_census(self):
        runs = [
            args
            for m in f.MODES
            for i in f.IDS
            for batch in f.BATCHES
            for args in decks.jobs(m, i, batch)
        ]
        self.assertEqual(len(runs), len(set(runs)))
        self.assertEqual(len(runs), 100)
        frozen = f.freeze()
        self.assertEqual(
            sum(fit["observations"] for fit in frozen["fit"].values()), 176
        )
        self.assertEqual(set(frozen["calibration_cases"]) & set(f.TAGS), {"w00061-3"})
        for m in f.MODES:
            for tag in f.TAGS:
                a = decks.setting(m, tag, "low")
                b = decks.setting(m, tag, "sham")
                self.assertEqual(a["period_ps"], b["period_ps"])
                self.assertNotEqual(a["monitor"], b["monitor"])
                lines = []
                for cfg in (a, b):
                    signals, _ = decks.signals(
                        cfg["a"], cfg["b"], cfg["monitor"], cfg["period_ps"]
                    )
                    vals = [
                        [
                            sum(signals[f"{kind}[{j}]"][k][1] << j for j in range(8))
                            for k in range(5)
                        ]
                        for kind in ("ui_in", "uio_in")
                    ]
                    self.assertEqual(
                        vals[0], [0, cfg["b"], cfg["monitor"], cfg["a"], cfg["a"]]
                    )
                    self.assertEqual(vals[1], [0, 31, 19, 48, 47])
                    lines.append(signals["clk"])
                self.assertEqual(lines[0], lines[1])

    def test_clock_and_sweep(self):
        data, columns, row = control()
        result = readout.read(data, columns, row)
        self.assertTrue(result["valid"])
        self.assertEqual(result["rail_aJ"], 9900000)
        self.assertEqual(len(result["settled"]), 124)
        self.assertEqual(len(result["edges"]), 125)
        bad = columns.index("37_CLK") + 1
        for i in range(480, 540):
            data[i][bad] = 0
        data[574][bad] = 1.2
        verdict = readout.read(data, columns, row)
        self.assertFalse(verdict["valid"])
        self.assertIn("37_CLK", verdict["veto"]["clock"])
        data[300][1] = 0
        with self.assertRaisesRegex(ValueError, "clock"):
            readout.read(data, columns, row)

    def test_no_measurement_from_an_unknown(self):
        sample, want = example()
        rows = [want[k].copy() for k, _ in readout.times(sample)]
        primary = readout.classify(rows, {}, sample)
        primary["rail_aJ"] = 100
        for step in range(8):
            bad = deepcopy(rows)
            bad[step][24] ^= 1
            spoiled = readout.classify(bad, {}, sample)
            spoiled["rail_aJ"] = 102
            self.assertFalse(spoiled["valid"])
            result = readout.combine({"base": primary, "fine": spoiled}, sample)
            self.assertTrue(all(lane["bit_pass"] is None for lane in result["lanes"]))
        bad = deepcopy(rows)
        bad[-1][48] ^= 1
        collateral = readout.classify(bad, {}, sample)
        self.assertTrue(collateral["valid"])
        self.assertIsNone(collateral["settled"][48])

    def test_resolution_disagreement(self):
        item, want = example()
        a = readout.classify([want[k] for k, _ in readout.times(item)], {}, item)
        a["rail_aJ"] = 120
        b = deepcopy(a)
        b["settled"][48 + item["bit"]] ^= 1
        result = readout.combine({"base": a, "fine": b}, item)
        self.assertTrue(result["valid"])
        self.assertEqual(result["resolution_disagreements"], [48 + item["bit"]])
        self.assertIsNone(result["lanes"][0]["bit_pass"])
        self.assertTrue(result["lanes"][1]["byte_pass"])
        with self.assertRaisesRegex(ValueError, "coverage"):
            readout.combine({"base": a}, item)
