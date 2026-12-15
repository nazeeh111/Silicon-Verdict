"""Independent arithmetic from the development inputs and small defect controls."""

import json
import unittest
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction as F

from scripts.archive_run import LIMIT, archive_limit

from . import protocol as p
from . import records
from .score import score


class Control(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = p.fixed()
        old, cls.history = p.calibration()
        cls.old = old
        cls.calls = {}
        for c in p.VIEWS:
            for mode in p.CONDITIONS:
                cls.calls[c + "/" + mode] = {
                    k: deepcopy(
                        cls.history["midpoint"][k + "/" + c]["controls_and_probe"][
                            "center"
                        ]
                    )
                    for k in p.STIMULI
                }

    def test_a_priori(self):
        decks = self.book["decks"]
        self.assertEqual(len(decks), 36)
        self.assertEqual(len({v["deck"] for v in decks.values()}), 36)
        self.assertFalse(
            {v["deck"] for v in decks.values()}
            & {v["deck"] for v in self.old["decks"].values()}
        )
        for name, pins in p.STIMULI.items():
            item = self.book["cases"][name]
            self.assertEqual(item["stimulus"], pins)
            for c, r in item["corner"].items():
                k = name + "/" + c
                mid = self.history["midpoint"][k]
                arrivals = [
                    F(mid["prediction"]["period_ps"]) * 1000 + round(z * 1000)
                    for z in mid["controls_and_probe"]["center"]["arrival_relative_ps"]
                ]
                self.assertEqual([F(*v) for v in r["arrival_fs"]], arrivals)
                common = F(82328 + 108445, 2)
                guards = {
                    "zero": 0,
                    "common": common,
                    "scaled": common * {"ff": 212, "tt": 336, "ss": 544}[c] / 336,
                }
                self.assertEqual(guards, {m: F(*v) for m, v in r["guards_fs"].items()})
                for mode, info in r["conditions"].items():
                    width = F(Decimal(info["period_ps"])) * 1000
                    h = mode.removesuffix("-fine")
                    self.assertEqual(width - max(arrivals[2:]), int(h[1:]) * 1000)
                    self.assertEqual(
                        decks[k + "/" + mode]["period_ps"], info["period_ps"]
                    )
                    self.assertEqual(
                        sorted(info["failed"]),
                        sorted(
                            code
                            for code, value in info["slack_twice_fs"].items()
                            if value <= 0
                        ),
                    )
                    for rule, g in guards.items():
                        forecast = [
                            item["old"] if width - t < g else item["new"]
                            for t in arrivals
                        ]
                        self.assertEqual(r["forecasts"][h][rule], forecast)
                self.assertEqual(
                    r["choices"],
                    {
                        "zero": "h50",
                        "common": "h100",
                        "scaled": "h175" if c == "ss" else "h100",
                    },
                )
                for control, meta in r["controls"].items():
                    self.assertEqual(self.old["decks"][k + "/" + control], meta)
        self.assertEqual(p.predict([1] * 4, 3, 2, 0, 1), [1] * 4)
        self.assertEqual(p.predict([1] * 4, 3, 3, 1, 0), [1] * 4)

    def test_scope(self):
        name = "audit-transient-headroom-" + "8" * 40
        self.assertEqual(archive_limit(name), 2 * LIMIT)
        self.assertEqual(archive_limit(name + "a"), LIMIT)
        self.assertEqual(archive_limit(name.replace("headroom", "arbitrary")), LIMIT)

    def evaluate(self, calls):
        return score(calls, self.book, self.history)

    def test_all_targets(self):
        out = self.evaluate(self.calls)
        self.assertTrue(out["complete"])
        self.assertFalse(out["physical"])
        self.assertEqual(out["scores"]["forecast"]["target"]["correct_bits"], 72)
        self.assertEqual(out["scores"]["forecast"]["all_old"]["incorrect_old"], 36)
        self.assertEqual(out["scores"]["forecast"]["all_new"]["incorrect_new"], 36)
        self.assertEqual(out["scores"]["qualified_of_18"], 18)
        self.assertEqual(out["scores"]["selections"]["h50"]["mean_excess_ps"], 0.0)

    def test_midpoint_is_not_evidence(self):
        synthetic = self.evaluate(self.calls)
        self.assertEqual(synthetic["evidence"], "unauthenticated_scoring_input")
        self.assertNotIn("records", synthetic)
        for c in p.VIEWS:
            for name in p.STIMULI:
                prior = json.loads(
                    (p.prior.DEST / c / "midpoint" / (name + ".json")).read_bytes()
                )
                for tag in p.CONDITIONS:
                    with self.assertRaisesRegex(ValueError, "not the assigned"):
                        records.binding(self.book, name, c, tag, prior)
                disguised = deepcopy(prior)
                idx = self.book["decks"][name + "/" + c + "/h50"]
                disguised["model"].update(
                    plan=p.PLAN, condition="h50", period_ps=idx["period_ps"]
                )
                disguised["record"]["input_sha256"] = idx["deck"]
                with self.assertRaisesRegex(ValueError, "not the assigned"):
                    records.binding(self.book, name, c, "h50", disguised)

    def test_missing(self):
        calls = deepcopy(self.calls)
        calls.pop("tt/h100-fine")
        report = self.evaluate(calls)
        self.assertFalse(report["complete"])
        self.assertIsNone(report["scores"])
        self.assertEqual(report["missing"], ["tt/h100-fine"])
        calls["tt/h150"] = self.calls["tt/h100"]
        with self.assertRaises(ValueError):
            self.evaluate(calls)

    def test_numeric_disagreement_and_denominators(self):
        calls = deepcopy(self.calls)
        calls["ff/h50-fine"]["stored"]["bits"][3] ^= 1
        calls["ss/h100"]["executed"]["strict"]["input"]["valid"] = False
        results = self.evaluate(calls)["scores"]
        self.assertEqual(results["qualified_of_18"], 16)
        self.assertIsNone(results["mae_ps"])
        for r in results["forecast"].values():
            self.assertEqual(r["unqualified_bits"], 8)
        self.assertIsNone(results["selections"]["h50"]["mean_excess_ps"])
        self.assertEqual(results["selections"]["zero"]["successes_of_6"], 5)
        self.assertEqual(results["selections"]["midpoint"]["successes_of_6"], 6)

    def test_split_and_reversal(self):
        calls = deepcopy(self.calls)
        for mode in ("h100", "h100-fine"):
            calls["tt/" + mode]["stored"]["bits"][3] ^= 1
        results = self.evaluate(calls)["scores"]
        self.assertEqual(results["split_cases"], ["stored/tt/h100"])
        cell = results["observed"]["stored/tt"]
        self.assertEqual(cell["nonmonotone_lanes"], [6])
        self.assertEqual(
            [x["old_to_new"] for x in cell["adjacent_changes"]], [False, True]
        )
        self.assertEqual(results["forecast"]["target"]["correct_bits"], 71)


if __name__ == "__main__":
    unittest.main()
