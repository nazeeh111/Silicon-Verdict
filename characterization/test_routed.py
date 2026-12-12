"""Tests of directed transitions, attribution boundaries and frozen predictions."""

from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
import json

from library import ROOT
from guard import strict
from forecast import EVIDENCE, bind
from opensta import censor
from transitions import FULL, BITS, flip, Signal, interval, minus
from bench.model import check_prediction, screened_lanes
from bench.study import evaluate, train


class Intervals(unittest.TestCase):
    def test_endpoint_subtraction(self):
        self.assertEqual(interval("-0.070:-0.071:-0.071"), (-71, -70))
        self.assertEqual(minus((120, 130), (-10, 11)), (109, 140))
        for t in ("??", "0.111", "0.1:0.2:0.3", "0.111:0.098:0.1051"):
            with self.assertRaises(ValueError):
                interval(t)

    def test_flip_truth_table(self):
        for i, mask in enumerate(BITS):
            self.assertEqual(mask.bit_count(), 32768)
            for j in range(16):
                self.assertEqual(flip(mask, j), mask if i != j else FULL ^ mask)

    def test_steady_side(self):
        x = Signal(BITS[0], 0)
        zero = Signal(0, FULL)
        self.assertEqual((x & zero).stable, FULL)
        self.assertEqual((x | ~zero).stable, FULL)
        # Reconvergence can leave the endpoints equal while a pulse is possible.
        self.assertEqual((x ^ x).value, 0)
        self.assertEqual((x ^ x).stable, 0)

    def test_faults(self):
        self.assertFalse(censor(2500, 2450, 50, 150, True))
        self.assertTrue(censor(2500, 2500, 50, 150, True))
        self.assertTrue(censor(2500, 2600, 50, 150, True))
        self.assertEqual(
            set(censor(2500, 2400, -1, 0, False)), {"short_path", "pulse", "quality"}
        )
        with self.assertRaises(ValueError):
            censor(float("nan"), 2450, 50, 150, True)


class Freeze(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = strict((EVIDENCE / "forecast.json").read_text())
        cls.vectors = [
            s["inputs"]
            for s in strict((EVIDENCE / "transitions.json").read_text())["stimuli"]
        ]

    def test_unbound(self):
        with self.assertRaises(ValueError):
            check_prediction(self.packet, "asic_silicon")
        self.assertEqual(screened_lanes(self.packet), {10, 11, 13})
        self.assertEqual(screened_lanes(self.packet | {"controls": {}}), {10, 11, 13})
        with self.assertRaises(ValueError):
            screened_lanes(self.packet | {"controls": {"40": ["invalid"]}})

    def test_binding_and_censor(self):
        # Unit-test data only. The numbers are placeholders, with no hardware meaning.
        plan = dict(
            schema="sv-plan-v1",
            condition_id="fixture",
            voltage_mv=1,
            temperature_c=1,
            tolerance_mv=1,
            tolerance_c=1,
            vectors=self.vectors,
            sweep_ps=[10, 20],
            guard_ps=30,
            repeats=1,
            seed=0,
            energy_lanes=[],
        )
        with tempfile.NamedTemporaryFile(dir=ROOT, suffix=".plan") as handle:
            p = Path(handle.name)
            p.write_text(json.dumps(plan))
            f = bind(self.packet, [p], "unit-test")
            self.assertEqual(f["periods_ps"], self.packet["periods_ps"])
            with self.assertRaises(ValueError):
                bind(self.packet, [p, p], "duplicate")
            p.write_text(json.dumps(plan | {"vectors": self.vectors[::-1]}))
            with self.assertRaises(ValueError):
                bind(self.packet, [p], "different")
        rows = [
            dict(
                die_id=str(i),
                condition="fixture",
                lab="unit",
                run_sha256=str(i),
                status={k: "bracketed" for k in range(2, 14)},
                observed={k: (900 + 20 * k, 910 + 20 * k) for k in range(2, 14)},
            )
            for i in range(3)
        ]
        alternate = deepcopy(f)
        alternate["controls"] = {}
        for arm in evaluate(alternate, rows):
            if arm["task"] == "fir35":
                self.assertIsNone(arm["summary"]["strict_fraction"])
                self.assertEqual(arm["summary"]["regret_count"], 0)
        # Complete banks alone may enter fitting. No training on a blocked replica.
        alternate["role"] = "calibration"
        # A stale numeric interval never overrides a censored or absent status.
        for row in rows:
            row["status"][2] = "control_censored"
        for arm in evaluate(alternate, rows):
            self.assertIsNone(arm["summary"]["strict_fraction"])
            self.assertEqual(arm["summary"]["regret_count"], 0)
        with self.assertRaises(ValueError):
            train(alternate, rows)
        for row in rows:
            del row["status"][2]
        with self.assertRaises(ValueError):
            train(alternate, rows)
        for row in rows:
            row["status"][2] = "bracketed"
            row["observed"][2] = None
        with self.assertRaises(ValueError):
            train(alternate, rows)

    def test_counter_limit(self):
        report = strict((EVIDENCE / "routed.json").read_text())["timing"]
        for corner in ("ff", "tt", "ss"):
            r = report["shuttle"][corner]
            blocked = {
                int(k) for k, v in r["periods_ps"].items() if v <= r["control_ps"]
            }
            self.assertEqual(blocked, {10, 11, 13})
            self.assertEqual(blocked, screened_lanes(self.packet))
            self.assertEqual(r["control"], "counter")
            self.assertEqual(r["limit_violations"], 0)
            for which in ("paired", "swapped"):
                self.assertLess(report[which][corner]["constrained_worst_ps"]["min"], 0)


if __name__ == "__main__":
    unittest.main()
