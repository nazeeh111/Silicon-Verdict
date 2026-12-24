"""Enforce the prospective score, segment decomposition and immutable evidence."""

import unittest
from copy import deepcopy
from fractions import Fraction

from manufacturing.records import digest, formatted

from .. import followup
from . import forecast, score


class Comparison(unittest.TestCase):
    def test_thresholds(self):
        def grade(a, b, **kwargs):
            return score.evaluate(
                {"single": True, "shift_fs": a},
                {"single": True, "shift_fs": b},
                5000,
                **kwargs,
            )["decision"]

        self.assertEqual(grade(-5005, -5005), "unresolved")
        self.assertEqual(grade(-5006, -5006), "pass")
        self.assertEqual(grade(-5009, -5009, segment=True), "unresolved")
        self.assertEqual(grade(-5011, -5011, segment=True), "pass")
        self.assertEqual(grade(-5001, -5006), "unresolved")
        self.assertEqual(grade(4994, 4994, stable=True), "pass")
        self.assertEqual(grade(-4995, -4995, stable=True), "unresolved")
        self.assertEqual(grade(5005, 5005, stable=True), "miss")
        self.assertEqual(grade(10, 10), "miss")
        result = score.evaluate(
            {"single": False, "shift_fs": -11}, {"single": True, "shift_fs": -11}, 0
        )
        self.assertEqual(result["decision"], "multiple_crossings")
        self.assertEqual(
            score.subtract((13, 10, 15, True), (19, 16, 20, False)),
            (-6, -10, -1, False),
        )

    def test_actual(self):
        waves = {k: followup.read(k) for k in forecast.JOBS}
        result = score.score(waves)
        self.assertEqual(formatted(result), score.REPORT.read_bytes())
        self.assertTrue(
            all(
                x["identical_samples"] and x["same_recovery"]
                for x in result["instrumentation"].values()
            )
        )
        self.assertEqual(len(result["instrumentation"]), 4)
        self.assertEqual(len(result["same_level_clamp"]), 4)
        for group, data in result["groups"].items():
            for name, row in data["cases"].items():
                for grid, changes in row["changes"].items():
                    for dx in changes.values():
                        low, high = dx["sample_range_fs"]
                        self.assertLessEqual(low, dx["shift_fs"])
                        self.assertLessEqual(dx["shift_fs"], high)
                    left, right = [
                        waves[group]["observations"][
                            f"side-{group}-{name}-{level}-{grid}"
                        ]
                        for level in (0, 1)
                    ]

                    def delay(trace):
                        return trace["summary"]["endpoints"]["29"]["last_delay_fs"]

                    self.assertEqual(
                        delay(left) - delay(right), changes["29"]["shift_fs"]
                    )
                if group in ("natural", "clamp"):
                    self.assertEqual(row["tests"]["B1_Y"]["decision"], "miss")
                    self.assertEqual(row["tests"]["B1"]["decision"], "pass")
                    self.assertEqual(row["tests"]["29"]["decision"], "pass")
        prospective = result["prospective"]
        self.assertEqual(
            set(prospective["pairs"]),
            {f"{v}-{k}" for v in ("tt", "ff", "ss") for k in (31, 32)},
        )
        for key, info in prospective["predictors"].items():
            magnitudes = []
            for pair, row in prospective["pairs"].items():
                entry = row["errors"][key]
                prior = forecast.load()["predictions"][pair[:2]]["delta_fs"][key]
                if prior is None:
                    self.assertIsNone(entry)
                    continue
                err = Fraction(str(prior)) - row["observed_fs"]
                self.assertEqual(entry["signed_error_fs"], err)
                self.assertEqual(entry["absolute_error_fs"], abs(err))
                magnitudes.append(abs(err))
            self.assertEqual(info["covered"], len(magnitudes))
            self.assertEqual(
                Fraction(info["mean_absolute_error_fs"]),
                sum(magnitudes) / len(magnitudes),
            )
        with self.assertRaises(ValueError):
            score.score({k: v for k, v in waves.items() if k != "slow"})

    def test_relabeling_and_forgery(self):
        original = followup.read("natural")
        self.assertEqual(digest(formatted(original)), followup.INDEX["natural"])
        for key in ("physical", "approved"):
            with self.assertRaises(ValueError):
                followup.validate("natural", {**original, key: True})
        with self.assertRaises(ValueError):
            followup.validate("clamp", original)
        # Even a locally self-consistent change to a manifest and all downstream
        # digests must fail the stored projection commitment.
        t = deepcopy(original)
        name = next(iter(t["observations"]))
        item = t["observations"][name]
        item["printed_sha256"] = "0" * 64
        receipt = t["receipt"]
        receipt["manifest"]["files"][
            followup.integrity.PREFIX + name + "-timing.json"
        ] = digest(formatted(item))
        receipt["pin"]["manifest_sha256"] = digest(formatted(receipt["manifest"]))
        with self.assertRaisesRegex(ValueError, "different retained observations"):
            followup.validate("natural", t)
        t = deepcopy(original)
        t["observations"][name]["internal"]["segment_fs"]["nor"] += 1
        with self.assertRaisesRegex(ValueError, "decomposition"):
            followup.validate("natural", t)
        with self.assertRaises(ValueError):
            followup.read("natural", fetch=True)


if __name__ == "__main__":
    unittest.main()
