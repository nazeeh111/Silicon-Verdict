"""Independently verify the transfer decisions, units, and actual controlled change."""

import csv
import json
import unittest
import zlib

from . import counterpart as x
from . import cross_score as scores
from . import project


class Study(unittest.TestCase):
    def test_status_only(self):
        for order in x.ORDERS:
            for density in (76, 82):
                if density == 82:
                    d = x.files(order + "-d82")
                    tagged = project.files(order + "-tagged")
                else:
                    d = x.stage.files(order)
                    tagged = x.files(order + "-76-tagged")
                self.assertEqual(set(d), set(tagged))
                changed = {k for k, v in d.items() if tagged[k] != v}
                self.assertEqual(
                    changed,
                    {
                        "src/project.v",
                        "info.yaml",
                        "test/tb.sv",
                        "test/xunit.py",
                        "docs/info.md",
                    },
                )
                self.assertEqual(d["src/config.json"], tagged["src/config.json"])
                left, right = d["src/project.v"], tagged["src/project.v"]
                self.assertEqual(left.count("{4'hd,invalid,done"), 1)
                self.assertEqual(
                    left.replace("{4'hd,invalid,done", "{4'he,invalid,done"), right
                )
                self.assertEqual(
                    json.loads(d["src/config.json"])["PL_TARGET_DENSITY_PCT"], density
                )

    def test_table_and_actions(self):
        root = scores.ROOT
        previous = json.loads((root / "results.json").read_bytes())
        self.assertFalse(previous["physical"])
        self.assertEqual(previous["decision"], "HOLD")
        self.assertEqual(len(previous["settings"]), 12)
        self.assertEqual(
            previous["unique_hashes"],
            {"gds_sha256": 12, "net_sha256": 12, "sdc_sha256": 1, "spef_sha256": 12},
        )
        self.assertEqual(previous["process_record_count"], 1)
        with (root / "choices.csv").open(newline="") as f:
            entries = list(csv.DictReader(f))
        self.assertEqual(len(entries), 108)
        pool = {(r["layout"], r["corner"], r["method"]): r for r in entries}
        self.assertEqual(len(pool), 108)
        data = json.loads(x.LOCK.read_bytes())["inputs"]
        for corner in x.LABELS:
            trial = previous["scores"][corner]
            self.assertEqual(trial["same_primary_choices"], 6)
            for rule in scores.RULES:
                losses = []
                absolute = []
                for case, info in data.items():
                    row = pool[case, corner, rule]
                    gap = int(row["observed_gap_fs"])
                    forecasts = info["forecast_twice_fs"][corner]
                    if rule in forecasts:
                        y = forecasts[rule]
                        self.assertEqual(int(row["twice_predicted_gap_fs"]), y)
                        chosen = "default" if y <= 0 else "neural"
                        absolute.append(abs(y - gap * 2))
                    else:
                        self.assertEqual(row["twice_predicted_gap_fs"], "")
                        chosen = "default" if rule == "always_direct" else "neural"
                    self.assertEqual(chosen, row["choice"])
                    # Relative costs in a coordinate system with Neural at zero.
                    cost = {"default": gap, "neural": 0}
                    losses.append(cost[chosen] - min(cost.values()))
                    self.assertEqual(losses[-1], int(row["excess_fs"]))
                summary = trial["totals"][rule]
                self.assertEqual(summary["wrong_choices"], sum(1 for v in losses if v))
                self.assertEqual(summary["total_excess_fs"], sum(losses))
                self.assertEqual(summary["maximum_excess_fs"], max(losses))
                if absolute:
                    self.assertEqual(
                        summary["twice_total_absolute_error_fs"], sum(absolute)
                    )
        outcome = previous["scores"]["tt"]
        self.assertEqual(outcome["totals"]["midpoint"]["total_excess_fs"], 178708)
        self.assertEqual(
            outcome["totals"]["control"]["twice_total_absolute_error_fs"], 1611670
        )
        self.assertEqual(outcome["outside_segment"], 1)

    def test_same_config_both_orders(self):
        root = scores.ROOT
        grid = json.loads((root / "results.json").read_bytes())["scores"]
        for order in x.ORDERS:
            for c in x.LABELS:
                first = grid[c]["gaps_fs_76_82"][order]
                self.assertLess(first["D"][1], -50000)
                self.assertGreater(first["tagged"][1], 50000)
                self.assertGreater(first["matched"][1], 50000)
                # Recover both zero-mask signs directly from the raw retained rows.
                path = root / "broadcast" / (order + "-d82-" + c + ".rpt.z")
                rpt = json.loads(zlib.decompress(path.read_bytes()))
                maxima = [
                    max(
                        r["period_fs"]
                        for d in ("fall", "rise")
                        for r in rpt["arithmetic"][d][i : i + 32]
                    )
                    for i in (0, 32)
                ]
                if order == "carryfliptile":
                    maxima.reverse()
                self.assertEqual(maxima[0] - maxima[1], first["D"][1])
                related = grid[c]["contrasts"][order]
                for k, a, b in (
                    ("interaction_tag_fs", "tagged", "D"),
                    ("interaction_selector_fs", "matched", "tagged"),
                ):
                    self.assertEqual(
                        related[k],
                        (first[a][1] - first[b][1]) - (first[a][0] - first[b][0]),
                    )

    def test_tie_policy(self):
        self.assertEqual(scores.loss(0, 3000), 3000)
        self.assertEqual(scores.loss(0, -3000), 0)
        self.assertFalse(scores.crosses(-50000, 50001))
        self.assertTrue(scores.crosses(-50001, 50001))


if __name__ == "__main__":
    unittest.main()
