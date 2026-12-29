"""Check each published row against the exact outcomes and representative windows."""

import json
import unittest
from fractions import Fraction as Q

from . import forecast as f
from . import records, score, windows


class Report(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((records.HERE / score.RESULT).read_bytes())
        cls.details = json.loads((records.HERE / windows.FILE).read_bytes())
        cls.tables = []
        rows = []
        for line in (f.HERE / "outcomes.md").read_text().splitlines() + [""]:
            if line.startswith("|"):
                rows.append([v.strip() for v in line.split("|")[1:-1]])
            elif rows:
                cls.tables.append(rows[2:])
                rows = []

    def test_predictions(self):
        self.assertEqual(list(map(len, self.tables)), [5, 8, 6, 2, 4])
        v = self.report["verdict"]
        self.assertEqual(v["improved_pairs"], 12)
        self.assertTrue(
            v["primary"] and v["coverage_prediction"] and v["linear_beats_transfer"]
        )
        self.assertFalse(v["higher_bit_prediction"])
        self.assertEqual(v["by_depth"]["108"]["minimum_fs"], 311836)
        for tap, rule, mean, worst, zero, target in self.tables[1]:
            data = self.report["errors"][tap][rule.lower()]
            for k, y in (("mae_fs", mean), ("worst_error_fs", worst)):
                self.assertEqual(format(float(Q(data[k]) / 1000), ",.3f"), y)
            self.assertEqual(
                [int(zero), int(target)],
                [data["mistakes"]["0"], data["mistakes"]["250000"]],
            )

    def test_population(self):
        for d, c, *row in self.tables[2]:
            t = {"Fast": "ff", "Typical": "tt", "Slow": "ss"}[c]
            result = self.report["clocks"][d + "/" + t]
            self.assertTrue(
                all(Q(x) > 0 for x in result["mean_direct_minus_neural_fs"])
            )
            for m in ("0", "1", "4"):
                paths = result["floors"][m]
                self.assertEqual(
                    [
                        paths[k][n]["fraction"]
                        for k in score.ARMS
                        for n in ("control", "word")
                    ][1::2],
                    row[1::2],
                )
                for k in score.ARMS:
                    self.assertEqual(paths[k]["arithmetic"], paths[k]["control"])
                if m == "0":
                    self.assertEqual(
                        [
                            paths[k][n]["fraction"]
                            for k in score.ARMS
                            for n in ("control", "word")
                        ],
                        row,
                    )

    def test_windows(self):
        row = self.details["panels"]["108/tt"]
        pair = row["first"]["separate"]
        self.assertEqual(pair["example"]["bits"], [5] * 4)
        self.assertEqual(row["first"]["common"]["example"]["bits"], [20] * 4)
        for i, (_, fast, slow, first, last) in enumerate(self.tables[3]):
            for k, v in (("fast_fs", fast), ("slow_fs", slow)):
                self.assertEqual(
                    pair["restrictions"][i][k], Q(v.replace(",", "")) * 1000
                )
            self.assertEqual(
                pair["ranges_ps"][i], [int(k.replace(",", "")) for k in (first, last)]
            )
        for (step, clocks, ratio, k), sample in zip(
            self.tables[4], row["curves"]["25000"], strict=True
        ):
            self.assertEqual(sample["separation_ps"], int(step))
            self.assertEqual(sample["fraction"], ratio)
            self.assertEqual(list(sample["classes"]), ["0/" + k])
            self.assertEqual(
                sample["example_ps"],
                [int(x.replace(",", "")) for x in clocks.split(" and ")],
            )
        self.assertEqual(row["curves"]["250000"], [])
        self.assertEqual(row["curves"]["95750"][-1]["fraction"], "1/2147483648")

    def test_auxiliary_constraints(self):
        record = records.read()
        self.assertEqual(len(record), 12)
        for row in record.values():
            self.assertEqual(row["selector_path_changes"], 0)
            self.assertEqual(row["control_views"], 21)
            with self.assertRaises(ValueError):
                records.shape({**row, "control_fs": 0})
            with self.assertRaises(ValueError):
                records.shape({**row, "sums": row["sums"][:1]})
        with self.assertRaisesRegex(ValueError, "timing ZIP"):
            records.validate_zip(b"invalid")


if __name__ == "__main__":
    unittest.main()
