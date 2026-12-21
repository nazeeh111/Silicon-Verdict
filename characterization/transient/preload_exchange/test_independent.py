"""Boundary cases for the independent SPICE reader. No measurements."""

import unittest
from copy import deepcopy

from . import independent, metric, test_metric


def printed(data):
    return "".join(" ".join(f"{x:.10e}" for x in row) + "\n" for row in data)


class Check(unittest.TestCase):
    def test_agree(self):
        for k in (31, 32):
            data = test_metric.waveform(k)
            floats = metric.reduce_trace(data, "tt", k, "coarse")
            result, brackets = independent.decimal_read(
                printed(data), "tt", k, "coarse"
            )
            self.assertEqual(result, floats)
            for key, group in brackets.items():
                self.assertEqual(len(group), 1)
                lft, rgt = group[0]
                stamp = floats["endpoints"][key]["crossings_fs"][0]
                self.assertTrue(lft < stamp <= rgt)
        data[400][3] = 1.1
        actual, brackets = independent.decimal_read(printed(data), "tt", 32, "coarse")
        self.assertEqual(actual, metric.reduce_trace(data, "tt", 32, "coarse"))
        self.assertEqual(len(brackets["30"]), 3)

    def test_reject_malformed(self):
        data = test_metric.waveform(31)
        for change in (
            "ramp",
            "stall",
            "touch",
            "units",
            "extra",
            "nan",
            "plateau",
            "gap",
            "swap",
        ):
            x = deepcopy(data)
            if change == "ramp":
                x[246][1] += 0.015
            if change == "stall":
                x[251][1] = 0.6
            if change == "touch":
                x[383][3] = 0.6
            if change == "units":
                x[212][0] *= 1000
            if change == "extra":
                x[621].append(0.0)
            if change == "nan":
                x[109][2] = float("nan")
            if change == "plateau":
                x[-70][4] = 0.25
            if change == "gap":
                x.pop(710)
            if change == "swap":
                for row in x:
                    row[4], row[3] = row[3], row[4]
            with self.subTest(change=change), self.assertRaises(ValueError):
                independent.decimal_read(printed(x), "tt", 31, "coarse")

    def test_strict_sensitivity(self):
        cases = {}
        for n in (31, 32):
            base = metric.reduce_trace(test_metric.waveform(n), "tt", n, "coarse")
            for grid in ("coarse", "fine"):
                for variant in ("original", "coupled"):
                    values = deepcopy(base)
                    cases[n, variant, grid] = values
                    if variant == "coupled":
                        for bit, difference in zip(
                            independent.PINS,
                            (4994, -4995, 5004, 5005, -5006, 0),
                            strict=True,
                        ):
                            values["endpoints"][str(bit)]["last_delay_fs"] += difference
                        item = values["endpoints"]["63"]
                        item["directions"] = [1, 0, 1]
                        item["monotone_threshold"] = False
        for mode in independent.PAIRS:
            summary = independent.paired_read(mode, "tt", cases)
            self.assertEqual(summary, metric.compare(mode, "tt", cases))
            for row in summary["rows"]:
                self.assertEqual(
                    [item["classification"] for item in row["lanes"].values()],
                    [
                        "within_band",
                        "unresolved",
                        "unresolved",
                        "outside_band",
                        "outside_band",
                        "multiple_crossings",
                    ],
                )


if __name__ == "__main__":
    unittest.main()
