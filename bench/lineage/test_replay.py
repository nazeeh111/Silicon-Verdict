"""Counterexamples and cross-checks on software data only."""

import tempfile
import unittest
from contextlib import contextmanager
from fractions import Fraction
from itertools import combinations_with_replacement, product
from pathlib import Path
from unittest.mock import patch

from .. import model, reduce
from . import campaign as c
from . import decision, demo, reader


@contextmanager
def replace(path, content):
    old = path.read_bytes()
    path.write_bytes(content)
    try:
        yield
    finally:
        path.write_bytes(old)


class Comparison(unittest.TestCase):
    def test_sharp_difference(self):
        choices = list(combinations_with_replacement((1, 2, 3), 2))
        count = 0
        for costs in product(choices, repeat=3):
            intervals = [tuple(map(Fraction, v)) for v in costs]
            possible = list(product(*(range(a, b + 1) for a, b in costs)))
            for i in range(3):
                sample = [Fraction(v[i], min(v)) - 1 for v in possible]
                self.assertEqual(
                    decision.loss(intervals, i), (min(sample), max(sample))
                )
                for j in range(3):
                    delta = [Fraction(v[i] - v[j], min(v)) for v in possible]
                    self.assertEqual(
                        decision.difference(intervals, i, j), (min(delta), max(delta))
                    )
                    count += 1
        self.assertEqual(count, 1944)

    def test_oracles(self):
        for which, reference in enumerate(demo.CONTROL):
            v = reader.read(reference)
            self.assertEqual(v["role"], "practice")
            t = tuple(r["task"] for r in v["chosen"])
            for a, b in product(range(256), repeat=2):
                if which:
                    expected = [(a - b) & 255] * 6 + [(5 * a + 7 * b) & 255] * 6
                else:
                    expected = [(a + b) & 255] * 6 + [(3 * a + 5 * b) & 255] * 6
                self.assertEqual(
                    reader.oracle(t, a, b, 8), [a, a ^ b, *expected, a ^ b, 8]
                )


class Transfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = reader.FOLDER.parents[1] / "build/lineage-tests"
        root.mkdir(parents=True, exist_ok=True)
        cls.temp = tempfile.TemporaryDirectory(dir=root, ignore_cleanup_errors=True)
        cls.base = Path(cls.temp.name) / "campaign"
        cls.result = demo.demo(cls.base)
        cls.training = cls.base / "calibration"
        cls.target = cls.base / "prospective"
        cls.seal = cls.base / "sealed"
        keys = reader.read(cls.base / "example-hashes.json")
        cls.params = (cls.training, cls.target, keys["calibration"], keys["target"])
        cls.published = keys["frozen"]

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_fixture_class(self):
        r = self.result
        self.assertFalse(
            r["independent_origin_verified"]
            or r["authorizes_testing"]
            or r["publishable_without_review"]
        )
        self.assertEqual(r["evidence"], "fixture")
        self.assertEqual((r["absent"], len(r["records"])), (["future-4"], 6))
        a, b = r["tasks"]
        self.assertEqual(
            [a["complete_cases"], a["unavailable"], a["absent"]], [2, 1, 1]
        )
        self.assertEqual(
            [b["complete_cases"], b["unavailable"], b["absent"]], [3, 0, 1]
        )
        effect = "mean_corrected_minus_extracted_regret"
        self.assertLess(a["conditional_on_complete_cases"][effect][1], 0)
        self.assertGreater(b["conditional_on_complete_cases"][effect][0], 0)
        self.assertIsNone(next(x for x in r["records"] if not x["eligible"])["loss"])
        fit = reader.read(self.seal / "model.json")
        self.assertEqual(
            fit["fit"]["included_by_die"],
            {"earlier-1": 12, "earlier-2": 12, "earlier-3": 6},
        )
        self.assertEqual(fit["absent"], ["earlier-4"])
        self.assertLess(fit["numerics"]["coefficient_distance_estimate"], 0.000001)
        self.assertEqual(
            c.encode(c.replay(*self.params, self.seal, self.published)),
            (self.base / "result.json").read_bytes(),
        )

    def test_against_independent_primary_evaluator(self):
        f, p, t = reader.design(self.training, "calibration")
        file = self.training / "layout.json"
        for die in f["enrolled"][:3]:
            folder = self.training / "runs" / die
            records = reader.one(folder, die, file, f, p, t)
            existing = reduce.summarize(folder, file)
            for other in existing:
                lane = other["lane"]
                self.assertEqual(records["status"][lane], other["status"])
                if other["status"] == "bracketed":
                    self.assertEqual(
                        records["observed"][lane],
                        (other["fail_lower_ps"], other["pass_upper_ps"]),
                    )

    def test_no_outcomes_for_fit(self):
        # Capture every opened path, including direct calls through Path.read_bytes.
        original = Path.open
        seen = []

        def watch(path, *args, **kwargs):
            seen.append(path)
            if path.is_relative_to(self.target / "runs"):
                self.fail("unseen campaign was opened")
            return original(path, *args, **kwargs)

        with patch.object(Path, "open", watch):
            _, preview = c.preview(*self.params)
        self.assertTrue(seen)
        self.assertEqual(model.digest(c.encode(preview)), self.published)

    def test_changes_and_aliases(self):
        dest = self.target / "layout.json"
        for key in (
            "changed",
            "device",
            "task",
            "process",
            "controls",
            "promotion",
            "precomputed",
        ):
            doc = reader.read(dest)
            if key == "changed":
                doc["periods_ps"]["2"] += 1
            elif key == "device":
                doc["enrolled"][0] = "earlier-1"
            elif key == "task":
                doc["task"]["3"] = "add"
            elif key == "process":
                doc["process"] = "elsewhere"
            elif key == "controls":
                doc["controls"] = {"42": ["unknown"]}
            elif key == "promotion":
                doc.update(evidence="asic_prediction", schema="sv-physical-v1")
            else:
                doc["corrected_ps"] = doc["periods_ps"]
            with (
                self.subTest(key=key),
                replace(dest, c.encode(doc)),
                self.assertRaises(ValueError),
            ):
                c.preview(
                    *self.params[:3],
                    self.params[3] if key == "changed" else model.sha(dest),
                )

    def test_overlapping_signatures(self):
        for root, role in ((self.training, "calibration"), (self.target, "prospective")):
            _, original, tasks = reader.design(root, role)
            reader.check_plan(original, tasks)
            for vectors in (
                [[0, 0, 128, 0]],
                [[0, 0, 5, 13]],
                [[6, 7, 128, 0]],
            ):
                with (
                    self.subTest(tasks=tasks, vectors=vectors),
                    self.assertRaisesRegex(ValueError, "ambiguous task signature"),
                ):
                    reader.check_plan(dict(original, vectors=vectors), tasks)

    def test_contradictory_source(self):
        for root in (self.training, self.target):
            file = root / "vehicle.json"
            vehicle = reader.read(file)
            impl = vehicle["implementations"]
            impl["set1_design0"]["source_sha256"] = impl["set0_design0"]["source_sha256"]
            with self.assertRaisesRegex(ValueError, "one source"):
                reader.identity(vehicle, model.digest(c.encode(vehicle)))

    def test_bad_periods(self):
        layout = self.target / "layout.json"
        for skew in (20_000_000_000, -20_000_000_000):
            doc = reader.read(layout)
            for lane in ("4", "5"):
                doc["features"][lane]["clock_skew_ps"] = skew
            with (
                replace(layout, c.encode(doc)),
                self.assertRaisesRegex(ValueError, "period"),
            ):
                c.preview(*self.params[:3], model.sha(layout))
        forecast = reader.read(self.seal / "prediction.json")
        for value in (0, -1, float("inf"), float("nan"), False):
            forecast["corrected_ps"]["5"] = value
            with self.assertRaisesRegex(ValueError, "finite and positive"):
                decision.report(forecast, [], forecast["enrolled"], self.published)

    def test_bound_clock_threshold(self):
        file = self.target / "layout.json"
        doc = reader.read(file)
        doc["clock_threshold_mv"] = 250
        with (
            replace(file, c.encode(doc)),
            self.assertRaisesRegex(ValueError, "different clock thresholds"),
        ):
            c.preview(*self.params[:3], model.sha(file))
        setup = self.target / "runs/future-1/setup.json"
        doc = reader.read(setup)
        doc["calibration"]["threshold_mv"] = 250
        with (
            replace(setup, c.encode(doc)),
            self.assertRaisesRegex(ValueError, "clock threshold differs"),
        ):
            c.replay(*self.params, self.seal, self.published)

    def test_condition(self):
        path = self.target / "plan.json"
        layout = self.target / "layout.json"
        base = reader.read(path)
        base["temperature_c"] += 1
        with replace(path, c.encode(base)):
            d = reader.read(layout)
            d["plans"] = [model.sha(path)]
            with (
                replace(layout, c.encode(d)),
                self.assertRaisesRegex(ValueError, "mixed conditions"),
            ):
                c.preview(*self.params[:3], model.sha(layout))

    def test_dropped_and_corrupted_files(self):
        ini = self.training / "runs" / "earlier-1"
        future = self.target / "runs" / "future-3"
        for target in [
            ini / "traces/00000005.csv",
            future / "raw.jsonl",
            self.seal / "prediction.json",
            self.seal / "model.json",
        ]:
            with (
                self.subTest(file=target.name),
                replace(target, target.read_bytes() + b" "),
                self.assertRaises(ValueError),
            ):
                c.replay(*self.params, self.seal, self.published)
        with self.assertRaises(ValueError):
            c.replay(*self.params, self.seal, "0" * 64)

    def test_control_veto(self):
        f, p, t = reader.design(self.training, "calibration")
        die = f["enrolled"][0]
        r = reader.one(
            self.training / "runs" / die, die, self.training / "layout.json", f, p, t
        )
        f["corrected_ps"] = f["periods_ps"]
        f["controls"] = {"2": ["unqualified path"]}
        trial = decision.evaluate(f, r, 0)
        self.assertFalse(trial["eligible"])
        self.assertIsNone(trial["difference"])
        self.assertIsNone(trial["lanes_ps"]["2"])


if __name__ == "__main__":
    unittest.main()
