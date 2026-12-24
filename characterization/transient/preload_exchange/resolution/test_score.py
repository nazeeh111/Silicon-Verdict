"""Reconstruct all reported signs directly from the portable CSV in integer fs."""

import csv
import json
import unittest
from decimal import Decimal

from .. import followup
from . import decks, score


class BoundaryLoad(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = score.check()
        with score.CSV.open() as stream:
            cls.rows = list(csv.DictReader(stream))

    def test_receipts(self):
        rows = self.summary["load_groups"]
        self.assertEqual(set(rows), {"light", "nominal", "heavy"})
        self.assertEqual(sum(r["time_rows"] for r in rows.values()), 450168)
        self.assertEqual(sum(r["fallbacks"] for r in rows.values()), 12)
        self.assertEqual(sum(len(r["repeated"]) for r in rows.values()), 4)
        for name, group in rows.items():
            self.assertEqual(followup.INDEX[name], group["retained"])
            for key, (count, pf) in score.CAPS.items():
                self.assertEqual(group["capacitors"][key]["n"], count)
                self.assertEqual(
                    Decimal(group["capacitors"][key]["pF"]),
                    Decimal(pf) * Decimal(group["scale"]),
                )

    def test_difference_bounds(self):
        self.assertEqual(len(self.rows), 36)
        index = {}
        for row in self.rows:
            key = row["load"], row["step_ps"], int(row["physical_bit"])
            self.assertNotIn(key, index)
            for prefix in ("original", "modular", "change"):
                self.assertLessEqual(
                    int(row[prefix + "_lo_fs"]), int(row[prefix + "_fs"])
                )
                self.assertLessEqual(
                    int(row[prefix + "_fs"]), int(row[prefix + "_hi_fs"])
                )
            self.assertEqual(
                int(row["change_fs"]), int(row["modular_fs"]) - int(row["original_fs"])
            )
            self.assertEqual(
                int(row["change_lo_fs"]),
                int(row["modular_lo_fs"]) - int(row["original_hi_fs"]),
            )
            self.assertEqual(
                int(row["change_hi_fs"]),
                int(row["modular_hi_fs"]) - int(row["original_lo_fs"]),
            )
            index[key] = row
        for name in ("light", "nominal", "heavy"):
            for label, neural in (("fixed", 31), ("slow", 30)):
                for policy, field in (("original", "original"), ("applied", "modular")):
                    rec = self.summary["load_groups"][name]["contrasts"][label][policy]
                    gaps = []
                    for grid, dt in (("one", "1"), ("half", "0.5")):
                        a, b = [index[name, dt, k] for k in (61, neural)]
                        point = int(a[field + "_fs"]) - int(b[field + "_fs"])
                        lo = int(a[field + "_lo_fs"]) - int(b[field + "_hi_fs"])
                        hi = int(a[field + "_hi_fs"]) - int(b[field + "_lo_fs"])
                        self.assertEqual(
                            (point, [lo, hi]),
                            (rec[grid]["gap_fs"], rec[grid]["bracket_fs"]),
                        )
                        self.assertTrue(rec[grid]["single"])
                        gaps.append(point)
                    self.assertGreater(gaps[0] * gaps[1], 0)
                    self.assertGreater(lo * hi, 0)
                    self.assertGreater(abs(gaps[1]), 2 * abs(gaps[1] - gaps[0]) + 5)
                    expected = -1 if label == "fixed" and name != "light" else 1
                    self.assertEqual(rec["rule"]["sign"], expected)
                    self.assertGreater(expected * gaps[1], 0)
        self.assertEqual(
            self.summary["prior"]["applied"]["fixed"]["bracket_fs"], [-2000, 2000]
        )
        self.assertEqual(
            self.summary["load_groups"]["nominal"]["contrasts"]["fixed"]["applied"][
                "half"
            ]["bracket_fs"],
            [-1500, -500],
        )

    def test_edited_voltage_result(self):
        record = json.loads((followup.FOLDER / "light.json").read_bytes())
        name = next(iter(decks.cases("light")))
        record["observations"][name]["summary"]["endpoints"]["61"]["last_delay_fs"] += 1
        with self.assertRaises(ValueError):
            followup.validate("light", record)
