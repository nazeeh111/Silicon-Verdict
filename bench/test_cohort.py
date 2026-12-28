"""Exercise the SV1 cohort guard with replayed software archives only."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from . import cohort, reduce, study
from .lineage import demo, reader
from .model import sha


class Cohort(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Path("build").mkdir(exist_ok=True)
        temp = TemporaryDirectory(dir="build")
        cls.addClassCleanup(temp.cleanup)
        early = Path(temp.name) / "calibration"
        base = demo.profile(early, 0)
        cls.cal = early / "layout.json"
        cls.train, plan, tasks = reader.design(early, "calibration")
        cls.runs, cls.rows = [], []
        for i, die in enumerate(cls.train["enrolled"][:3]):
            demo.write_fixture(early, cls.cal, base, i)
            run = early / "runs" / die
            cls.runs.append(run)
            cls.rows.append(reader.one(run, die, cls.cal, cls.train, plan, tasks))

        # A valid SV1 archive at a different scope threshold, same condition ID.
        base["calibration"]["threshold_mv"] = 450
        demo.write_fixture(early, cls.cal, base, 3)
        cls.other = early / "runs" / cls.train["enrolled"][3]
        row = reduce.summarize(cls.other, cls.cal)[0]
        cls.other_row = {
            "die_id": row["device_id"],
            "condition": row["condition_id"],
            "run_sha256": row["run_sha256"],
        }

    def test_fixture_is_ineligible(self):
        out = self.cal.parent / "forbidden.json"
        for action in ("fit", "evaluate"):
            with (
                self.subTest(action=action),
                self.assertRaisesRegex(ValueError, "incompatible prediction evidence"),
            ):
                cohort.main(
                    [action, str(self.cal), *map(str, self.runs), "--out", str(out)]
                )
            self.assertFalse(out.exists())

    def test_replayed_fixture_math(self):
        args = self.train, self.rows, self.runs, sha(self.cal)
        report = cohort._report("fit", *args)
        self.assertEqual(report["evidence"], "fixture")
        self.assertFalse(
            report["authorizes_testing"] or report["publishable_without_review"]
        )
        self.assertEqual(report["condition"]["clock_threshold_mv"], 500)
        self.assertEqual(
            report["intervals_by_die"],
            {"earlier-1": 12, "earlier-2": 12, "earlier-3": 6},
        )
        self.assertEqual(report["fit"]["evidence"], "fixture")
        self.assertEqual(report["fit"]["observations"], 30)
        groups = cohort._report("evaluate", *args)["groups"]
        self.assertEqual(len(groups), 4)
        self.assertTrue(all(g["summary"]["devices"] == 3 for g in groups))

    def test_mixed_and_repeated_runs_stop_before_fit(self):
        for run, row, error in (
            (self.other, self.other_row, "mixed conditions"),
            (self.runs[0], self.rows[0], "repeated die"),
            (self.runs[1], self.rows[0], "archive changed"),
        ):
            with self.subTest(error=error), patch.object(study, "train") as train:
                with self.assertRaisesRegex(ValueError, error):
                    cohort._report(
                        "fit",
                        self.train,
                        self.rows + [row],
                        self.runs + [run],
                        sha(self.cal),
                    )
                train.assert_not_called()

    def test_held_out_or_different_tasks_require_their_own_reader(self):
        for change, error in (
            ({"role": "prospective"}, "two-vehicle"),
            ({"task": {k: "sub" for k in self.train["task"]}}, "SV1 oracle"),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                cohort.check_scope("evaluate", self.train | change)

    def test_wrong_evidence_and_threshold_rejected_before_fit(self):
        for change, error in (
            ({"evidence": "asic_prediction"}, "wrong archive evidence"),
            ({"evidence": "fpga"}, "wrong prediction evidence"),
            ({"clock_threshold_mv": 499}, "declared clock threshold"),
        ):
            with self.subTest(error=error), patch.object(study, "train") as train:
                with self.assertRaisesRegex(ValueError, error):
                    cohort._report(
                        "fit", self.train | change, self.rows, self.runs, sha(self.cal)
                    )
                train.assert_not_called()
