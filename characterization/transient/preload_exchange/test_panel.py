"""Cross-layer checks on all six views, twelve archives and 432 endpoint delays."""

import csv
import io
import unittest

from manufacturing.records import digest, formatted

from . import independent, panel


class ThreePolicies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.sources = panel.reduce_panel()
        cls.summary = panel.report(cls.rows, cls.sources)

    def test_evidence_population(self):
        obs = [q for group in self.sources.values() for q in group.values()]
        self.assertEqual(
            [
                sum(r[name] for r in obs)
                for name in ("traces", "rows", "fallback", "multi")
            ],
            [72, 469056, 39, 0],
        )
        self.assertEqual(formatted(self.summary), panel.OUT.read_bytes())
        self.assertEqual(
            digest(formatted(self.summary)),
            "8ae968b439b35cbcf0ce00004f66db9811df16b2f4e19d2ed8e3300f08d17903",
        )
        for c in ("tt", "ff", "ss"):
            result = self.summary["endpoint_changes"][c]
            for item in result.values():
                self.assertEqual(item["selected"]["outcome"], {"within_band": 8})
            self.assertEqual(
                result["coupled_minus_original"]["all_six"]["outcome"],
                {"within_band": 24},
            )
            self.assertEqual(
                result["applied_minus_original"]["all_six"]["outcome"],
                {"within_band": 22, "outside_band": 2},
            )

    def test_outliers(self):
        for name in ("applied_minus_original", "applied_minus_coupled"):
            flags = {
                (s["mode"], s["corner"], s["ones"], int(bit))
                for s in self.rows
                for bit, result in s["comparisons"][name]["lanes"].items()
                if result["classification"] != "within_band"
            }
            self.assertEqual(
                flags,
                {
                    ("carryfliptile", c, k, 29)
                    for c in ("ff", "tt", "ss")
                    for k in (31, 32)
                },
            )

    def test_grade_depends_on_endpoint(self):
        z = self.summary["endpoint_selection"]["carryfliptile-ss-31"]
        self.assertEqual(z["fixed"], [61, 31])
        self.assertEqual(z["corner"], [61, 30])
        self.assertEqual(z["gaps_fs"]["fixed"], [-2639, -2650, -1050])
        self.assertEqual(z["gaps_fs"]["corner"], [36270, 36257, 37245])
        self.assertEqual(z["fixed_intervals_fs"][-1], [-2000, 2000])
        self.assertEqual(z["static_order"], 0)

    def test_algebra_and_identities(self):
        for r in self.rows:
            self.assertEqual(r["pins"], list(independent.PAIRS[r["mode"]][r["ones"]]))
            u, v, w = (
                r["comparisons"][n]
                for n in (
                    "coupled_minus_original",
                    "applied_minus_coupled",
                    "applied_minus_original",
                )
            )
            for g in ("coarse", "fine"):
                self.assertEqual(
                    u["change_fs"][g] + v["change_fs"][g], w["change_fs"][g]
                )
                for pin in map(str, independent.PINS):
                    changes = [val["lanes"][pin]["delta_fs"][g] for val in (u, v, w)]
                    self.assertEqual(sum(changes[:2]), changes[2])

    def test_csv_and_deliberate_corruption(self):
        string = io.StringIO()
        panel.export(self.rows, string)
        entries = list(csv.DictReader(io.StringIO(string.getvalue())))
        self.assertEqual(len(entries), 432)
        self.assertEqual(
            len(
                {
                    tuple(
                        e[k]
                        for k in (
                            "layout",
                            "view",
                            "low_ones",
                            "policy",
                            "grid",
                            "physical_index",
                        )
                    )
                    for e in entries
                }
            ),
            432,
        )
        self.assertEqual(sum(int(e["fixed"]) for e in entries), 144)
        self.assertEqual(sum(int(e["selected_in_view"]) for e in entries), 144)
        self.assertEqual(sum(int(e["fallback"]) for e in entries), 39 * 6)
        for r in entries:
            self.assertEqual(r["evidence"], "simulated_branch")
            self.assertTrue(
                int(r["lower_sample_fs"])
                <= int(r["delay_fs"])
                <= int(r["upper_sample_fs"])
            )
        # One view or one policy cannot stand in for an omitted observation.
        with self.assertRaises(ValueError):
            panel.report(self.rows[1:], self.sources)
        with self.assertRaises(ValueError):
            panel.compare("carrytile", "tt", {}, ("coupled", "original"))
        with self.assertRaises(ValueError):
            panel.corner_pins(
                {"lanes": [{"target_bits": [28], "method": "neural", "lane": 0}]}
            )


if __name__ == "__main__":
    unittest.main()
