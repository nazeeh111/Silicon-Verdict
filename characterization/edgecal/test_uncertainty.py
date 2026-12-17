"""Exact artificial controls for lattice boundaries and independent voltage errors."""

import unittest
from copy import deepcopy
from fractions import Fraction as Q
from itertools import product

from manufacturing.records import require

from . import calibration as cal
from . import collect, reader, study, uncertainty


def pulse(slope=1200, separation=5000000):
    points = (700000, 1300000, 700000 + separation, 1300000 + separation)
    return {
        "start_fs": "0",
        "stop_fs": str(points[-1] + 900000),
        "target_fs": separation,
        "edges_fs": [
            [str(t + (j - 50) * slope * ((-1) ** i)) for j in collect.LEVELS]
            for i, t in enumerate(points)
        ],
    }


def synthetic():
    return {
        (m, v, k, q, ch): pulse(1200, 5000000 if k == "d" else 1532000)
        for m, v, k, q, ch in product(
            ("a", "b"), ("u", "v"), "abcd", ("base", "fine"), ("pad", "clk")
        )
    }


def oracle(wave, step, p, table):
    """No compressed axis. Directly render every allowed label for one phase."""
    n = 0
    choices = []
    while (t := p + n * step) <= wave.stop:
        y = Q(0)
        for i, row in enumerate(wave.rows):
            base = row[31]
            z = Q(50) + (t - base) * ((-1) ** i) / 1200
            if i % 2 == 0 and z < 19 or i % 2 and z > 81:
                break
            y = max(Q(0), min(Q(100), z))
        choices.append(sorted({reader.encode(y + v) for v in (-1, 0, 1)}))
        n += 1
    low = []
    high = []
    for bins in product(*choices):
        reading = reader.read(bins, step, table)
        a, b = reading["period_fs"]
        low.append(a)
        high.append(b)
    require(low, "no completions")
    return min(low), max(high)


class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = synthetic()
        cls.table = cal.train(cls.data)["offsets_fs"]["pad"]
        cls.wave = cal.Wave.restore(pulse())

    def test_no_test_fit(self):
        dirty = deepcopy(self.data)
        for k in dirty:
            if k[2] != "d":
                dirty[k] = {"test": "never seen"}
        self.assertEqual(cal.train(self.data), cal.train(dirty))
        del dirty["a", "u", "d", "base", "pad"]
        with self.assertRaises(ValueError):
            cal.train(dirty)

    def test_known_intervals(self):
        self.assertEqual(self.table["rise"]["50"], [-3200, 4400])
        self.assertEqual(self.table["fall"]["50"], [-4400, 3200])
        self.assertEqual(reader.encode(Q("80")), 80)
        self.assertEqual(reader.encode(Q("19.999")), 19)
        self.assertEqual(reader.encode(Q("20")), 20)
        self.assertEqual(reader.encode(Q("79.999")), 79)
        for x in (0, 8, 100, 16.0, True):
            with self.assertRaises(ValueError):
                reader.pitch(x)

    def test_extrema_against_all_labels(self):
        step = reader.pitch(16)
        axis = uncertainty.Lattice.make(self.wave, step)
        out = {
            k: {int(j): v for j, v in group.items()} for k, group in self.table.items()
        }
        for k in (0, 1, axis.size // 3, axis.size - 2, axis.size - 1):
            got = uncertainty.envelope(axis, k, out)
            self.assertEqual(got[:2], oracle(self.wave, step, axis.time(k), self.table))
            for side in (0, 1):
                trace = uncertainty.witness(axis, k, side, out)
                self.assertEqual(trace["period_fs"][side], got[side])

    def test_missing_or_disordered(self):
        with self.assertRaisesRegex(ValueError, "segmentation"):
            reader.read([19, 50, 80, 32, 19], 62500, self.table)
        with self.assertRaisesRegex(ValueError, "offsets"):
            reader.read([19, 74, 74, 80, 30, 19, 30, 80, 30, 19], 62500, self.table)
        with self.assertRaisesRegex(ValueError, "samples"):
            reader.read([19, True, 19], 62500, self.table)
        with self.assertRaisesRegex(ValueError, "segmentation"):
            reader.read([19, 30, 19, 30, 80, 30, 19, 30, 80, 30, 19], 62500, self.table)

    def test_shape_and_coverage(self):
        for rate in cal.RATE:
            r = uncertainty.study(self.wave, self.table, rate, 5000000)
            self.assertEqual(r["status"], "pass")
            self.assertLessEqual(r["period_fs"][0], 5000000)
            self.assertGreaterEqual(r["period_fs"][1], 5000000)
            self.assertEqual(r["cells"], r["accepted"])
        r = uncertainty.study(
            cal.Wave.restore(pulse(slope=2700)), self.table, 16, 5000000
        )
        self.assertEqual(r["status"], "outside_calibration")
        t = cal.Wave.restore(pulse(slope=320))
        data = {k: pulse(slope=320) for k in self.data}
        fast = cal.train(data)["offsets_fs"]["pad"]
        self.assertEqual(
            uncertainty.study(t, fast, 16, 5000000)["status"], "unresolved"
        )
        self.assertEqual(
            uncertainty.study(self.wave, self.table, 16, 4900000)["status"], "wide"
        )

    def test_second_sweep(self):
        from . import certificate

        source = pulse()
        source["edges"] = [
            dict(zip(range(19, 82), row, strict=True)) for row in self.wave.rows
        ]
        table = {k: {int(j): v for j, v in d.items()} for k, d in self.table.items()}
        for rate in cal.RATE:
            result = uncertainty.study(self.wave, self.table, rate, 5000000)
            self.assertGreater(certificate.verify_case(source, table, rate, result), 0)
            for attack in ("time", "label", "calibration", "forced"):
                altered = deepcopy(result)
                if attack == "time":
                    altered["period_fs"][0] -= 1
                if attack == "label":
                    altered["extremes"][0]["bins"][0] = 70
                if attack == "calibration":
                    altered["needed_fs"] += 1
                if attack == "forced":
                    altered["status"] = "wide"
                with (
                    self.subTest(attack=attack, rate=rate),
                    self.assertRaises(ValueError),
                ):
                    certificate.verify_case(source, table, rate, altered)

    def test_one_sided_calibration(self):
        from . import certificate

        table = {
            kind: {int(j): v for j, v in items.items()}
            for kind, items in self.table.items()
        }
        # Extend just one outside level while keeping the 50% instant fixed.
        # Its deviation is exact and does not cancel against the opposite side.
        for edge, j, change in (
            (0, 81, 37),
            (0, 19, -113),
            (1, 81, -217),
            (1, 19, 610),
        ):
            altered = pulse()
            row = altered["edges_fs"][edge]
            row[j - 19] = str(int(row[j - 19]) + change)
            trace = cal.Wave.restore(altered)
            instants = [dict(zip(range(19, 82), z, strict=True)) for z in trace.rows]
            self.assertEqual(cal.validate(trace, self.table)["needed_fs"], abs(change))
            self.assertEqual(certificate.slack(instants, table), abs(change))

    def test_exact_phase_ties(self):
        # [21,79) spans 58 unit steps. Each outside ambiguous band spans two.
        from . import certificate

        levels = [{k: k for k in range(19, 82)}] * 4
        for h, target in ((58, True), (59, False), (2, True), (1, False)):
            self.assertEqual(certificate.topology(levels, h), target)
        row = cal.Wave.restore(pulse())
        axis = uncertainty.Lattice.make(row, 62500)
        require(len(axis.cuts) > 6, "finite sweep")
        for i, curve in enumerate(row.rows):
            for j in collect.LEVELS:
                n, p = divmod(curve[j - 19], 62500)
                cell = 2 * axis.cuts.index(p)
                result = {k: (a, b) for k, a, b in axis.samples(i, cell)}
                self.assertEqual(result[n], (max(j - 1, 19), min(j + 1, 80)))

    def test_decision(self):
        cases = {
            study.code("x", "y", k, q, "clk", 16): {
                "period_fs": [a - 2000, a + 2000],
                "target_fs": 1532000,
            }
            for k, a in (("b", 1525000), ("c", 1532000))
            for q in collect.d.SETTINGS
        }
        self.assertEqual(
            study.contrast(cases, "x", "y", 16)["guaranteed_lead_fs"], 3000
        )
        cases[next(iter(cases))]["period_fs"] = [1500000, 1534000]
        self.assertEqual(study.contrast(cases, "x", "y", 16)["status"], "not_certified")
        cases[next(iter(cases))] = {}
        self.assertEqual(study.contrast(cases, "x", "y", 16)["status"], "unresolved")
