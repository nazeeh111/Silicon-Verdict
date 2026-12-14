"""Independent double-precision cross-check using the published flat table."""

import itertools
import math
import unittest
from statistics import mean

from audit import METHODS, VIEWS, read, rows
from diagnostics import build, log_errors


class DiagnosticTest(unittest.TestCase):
    def test_reference_and_ratios(self):
        with self.assertRaises(ValueError):
            log_errors(1, 0, 1)
        results = build()
        self.assertIs(results["device_tested"], False)
        self.assertIs(results["refitted"], False)
        frozen = read("lock.json")["test"]
        table = [r for r in rows("periods.csv") if r["cohort"] == "test"]
        for key in ["routed", *VIEWS]:
            with self.subTest(view=key):
                pre, corrected, diff = [], [], []
                flips = 0
                for task, forecast in frozen.items():
                    group = {r["method"]: r for r in table if r["task"] == task}
                    self.assertEqual(set(group), set(METHODS))
                    for a, b in itertools.combinations(group, 2):
                        d = int(group[a]["ideal"]) - int(group[b]["ideal"])
                        flips += (
                            d
                            * (
                                float(forecast["ratios"][a])
                                - float(forecast["ratios"][b])
                            )
                            < 0
                        )
                    for m in ("direct", "binary", "skew"):

                        def relative(k, candidate=group[m], reference=group["signed"]):
                            return math.log(int(candidate[k])) - math.log(
                                int(reference[k])
                            )

                        truth = relative(key)
                        pre.append(abs(relative("ideal") - truth))
                        corrected.append(
                            abs(math.log(float(forecast["ratios"][m])) - truth)
                        )
                    diff.append(mean(corrected[-3:]) - mean(pre[-3:]))
                s = results["views"][key]["summary"]
                self.assertEqual(flips, s["strict_order_changes"])
                self.assertEqual(sum(x < 0 for x in diff), s["tasks_closer"])
                self.assertEqual(
                    sum(x < y for x, y in zip(corrected, pre)), s["ratios_closer"]
                )
                deleted = [mean(diff[:i] + diff[i + 1 :]) for i in range(12)]
                for x, y in zip(
                    [min(deleted), max(deleted)], s["leave_one_out_delta_mae"]
                ):
                    self.assertAlmostEqual(x, float(y), places=11)
                for name, sample in (("pre", pre), ("corrected", corrected)):
                    self.assertAlmostEqual(
                        mean(sample), float(s["errors"][name]["mae"]), places=11
                    )
                    self.assertAlmostEqual(
                        math.sqrt(mean(x * x for x in sample)),
                        float(s["errors"][name]["rmse"]),
                        places=11,
                    )


if __name__ == "__main__":
    unittest.main()
