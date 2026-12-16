"""Mutation controls for the attempted-run denominator and transfer calculation."""

import csv
import unittest
from fractions import Fraction as F

from . import assess, check, forecast, frame


class Partitions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = frame.SOURCE.read_bytes()
        cls.blocks = frame.verify(cls.data)
        cls.rows = list(csv.DictReader(cls.data.decode("ascii").splitlines()))

    def test_changed_file(self):
        with self.assertRaisesRegex(ValueError, "unrecognized"):
            forecast.forecast(self.data + b"\n")
        with self.assertRaisesRegex(ValueError, "only allocation"):
            frame.partition([(1, tuple(self.rows[0].values()))])
        for mode in ("remove", "repeat", "rename", "tag"):
            records = list(frame.inputs(self.data))
            if mode == "remove":
                records.pop()
            elif mode == "repeat":
                records.append(records[0])
            elif mode == "rename":
                records[7] = (8, records[0][1])
            else:
                records[1] = (1, records[1][1])
            with self.subTest(issue=mode), self.assertRaises(ValueError):
                frame.partition(records)

    def test_disjoint(self):
        dev = list(frame.development(self.data))
        self.assertEqual(len(dev), 320)
        self.assertTrue(all(r["design"] == "spm" for r in dev))
        for clock in frame.PERIOD:
            self.assertEqual(
                sum(r["tag"].startswith(f"spm_c{clock:03d}_") for r in dev), 40
            )
        outside = {
            self.rows[i - 1]["tag"]
            for b in self.blocks.values()
            if b["role"] != "development"
            for group in b["positions"]
            for i in group
        }
        self.assertFalse(outside.intersection(r["tag"] for r in dev))
        with self.assertRaisesRegex(ValueError, "training"):
            forecast.fit(
                [*dev, next(r for r in self.rows if r["design"] == "picorv32")]
            )
        frozen = forecast.freeze(self.data)
        self.assertEqual(len(frozen["predictions"]), 280)
        self.assertEqual(frozen["training"]["identical"], [[0, 1], [0, 2], [1, 2]])
        self.assertEqual(forecast.fit(list(reversed(dev))), frozen["training"])

    def test_missing_fields(self):
        src = next(r for r in self.rows if r["status"] == "PASS")
        self.assertIsNotNone(assess.decode(1, src).closed)
        for field in ("critical_path_ns", "spef_wns", "spef_tns"):
            for entry in ("-1", "N/A", ""):
                candidate = assess.decode(1, src | {field: entry})
                self.assertIsNone(candidate.usable)
                self.assertIsNone(candidate.closed)
        for x in ("-0.01", "-1.01"):
            candidate = assess.decode(1, src | {"spef_wns": x})
            self.assertIsNotNone(candidate.usable)
            self.assertIsNone(candidate.closed)
        for field, entry in (
            ("critical_path_ns", "1/2"),
            ("status", "ok"),
            ("spef_wns", "?"),
        ):
            with self.assertRaises(ValueError):
                assess.decode(1, src | {field: entry})
        self.assertIsNone(assess.decode(1, src | {"status": "FAIL"}).usable)

    def test_loss(self):
        x = (F(7), None, F(2), F(4))
        self.assertEqual(assess.point(x, "03"), (F(1, 2), 4, 1))
        self.assertEqual(assess.point(x, "1"), (1, None, None))
        self.assertEqual(assess.point((None,) * 4, "01"), (1, None, None))
        self.assertEqual(assess.delta((None, None, None, F(4)), ("03", "01")), -1)
        self.assertEqual(assess.delta((None, F(4), None, None), ("03", "01")), 1)
        self.assertIsNone(assess.vertices((None, F(".005"), None, None), ("03", "01")))

    def test_coverage(self):
        report = assess.replay()
        section = report["sets"]["transfer"]["usable"]
        self.assertEqual(
            [section[key] for key in ["wins", "ties", "losses"]], [31, 71, 0]
        )
        self.assertEqual(section["fixed"]["03"], section["fixed"]["3"])
        self.assertEqual(section["both_returned"]["n"], 13)
        self.assertEqual(report["repeated_different"], 48)
        for mode in ("usable", "closed"):
            z = report["extensions"][mode]
            self.assertTrue(
                all(v == ["0", "0"] for v in z["cpu_repeated_ranges"].values())
            )
            self.assertEqual(z["accelerator_120_outer"], ["-23/24", "23/24"])

    def test_status_and_multiplicity(self):
        _, _, _, groups, pairs, _ = assess.evidence(self.data)
        records = [v for row in groups["transfer"].values() for v in row]
        self.assertEqual(
            sum(
                r.status == "FAIL"
                and r.arrival is not None
                and r.arrival > 0
                and r.post is not None
                and r.post < 0
                for r in records
            ),
            115,
        )
        self.assertEqual(
            sum(r.status == "PASS" and r.post == r.tns == 0 for r in records), 56
        )
        self.assertEqual(
            sorted(k for item in pairs for k in item["positions"]),
            list(range(753, 897)),
        )
        for item in pairs:
            a, b = item["positions"]
            self.assertEqual(a + 1, b)
            self.assertEqual(list(self.rows[b - 1].values())[7:17], ["N/A"] * 10)

    def test_independent(self):
        record = check.verified()
        self.assertEqual(
            record["diagnostic"]["minimum_margin_ns_over_other_usable_strategies"],
            "0.49",
        )
        with self.assertRaisesRegex(ValueError, "tag"):
            row = self.rows[0]
            check.assigned([list((row | {"density": "0.7"}).values())])
        with self.assertRaisesRegex(ValueError, "box could change"):
            check.diagnose({"x": [check.D(1), None, None, check.D(".999")]}, {})


if __name__ == "__main__":
    unittest.main()
