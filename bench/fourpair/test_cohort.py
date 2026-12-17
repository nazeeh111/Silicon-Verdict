"""Falsification tests at the enrollment, waveform and decision boundaries."""

import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from ..fourway import plan
from ..model import loads, sha
from ..recording import line
from . import decision, evidence, exercise, roster


class Cohort(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "paired"

    def small(self):
        exercise.prepare(
            self.root,
            ndevices=1,
            conditions=exercise.CONDITIONS[:1],
            selected=["w00717-3"],
        )
        return roster.freeze(self.root, 120)

    def test_enrolled_denominators(self):
        receipt = exercise.exercise(self.root)
        self.assertEqual(
            receipt, loads(Path(__file__).with_name("example.json").read_bytes())
        )
        report = loads((self.root / "score.json").read_bytes())
        self.assertEqual(sha(self.root / "score.json"), receipt["score"])
        self.assertFalse(
            report["origin_verified"]
            or report["eligible_for_training"]
            or report["physical_admission"]
        )
        self.assertEqual(
            report["run_status"], {"complete": 10, "interrupted": 1, "absent": 1}
        )
        self.assertEqual(len(report["by_condition_and_probe"]), 6)
        for item in report["by_condition_and_probe"]:
            self.assertEqual(item["bit"]["enrolled"], 3)
            self.assertEqual(item["byte"]["planned_method_pairs"], 18)
            self.assertEqual(item["bit"]["status"]["unpaired"], 1)
            if item["group"] == "shared":
                self.assertEqual(
                    item["bit"]["strict_winner_switches"],
                    [2, 3] if item["condition"] == "base" else [1, 2],
                )
                self.assertEqual(item["byte"]["strict_winner_switches"], [0, 1])
            if item["group"] == "directed":
                self.assertEqual(item["bit"]["status"]["unresolved"], 1)
        for r in report["rows"]:
            if r["condition"] == "hot" or "complete" != r["coverage"][0]:
                self.assertIsNone(r["rail_exchanged_minus_original_pj"])
        run = "d1-hot-exchange4"
        index, plans = roster.reopen(self.root, receipt["roster"])
        folder = self.root / "raw" / run
        file = folder / "000000.csv"
        file.write_bytes(file.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "trace"):
            evidence.interrupted(folder, plans[run], index["plans"][run])

    def test_enrollment_failures(self):
        exercise.prepare(self.root, ndevices=4)
        reg, book = roster.inventory(self.root, 310)
        for env in reg["conditions"]:
            first = [b["sequence"][0] for b in reg["blocks"] if b["condition"] == env]
            self.assertEqual(sum(k.endswith("-four") for k in first), 2)
        item = "d1-base-four"
        for field, value in (
            ("procedure", "0" * 64),
            ("selected", ["target"]),
            ("guard_ps", 5000),
            ("device_id", "D1"),
            ("lab_id", "changed"),
            ("temperature_c", 40),
            ("source", plan.EXPERIMENT),
            ("condition_id", "other"),
        ):
            variant = deepcopy(book)
            variant[item][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                roster.arrange(variant, 310)
        del book[item]
        with self.assertRaisesRegex(ValueError, "missing planned assignment"):
            roster.arrange(book, 310)

    def test_integration_alignment(self):
        # Exercise only the matching rules, with clearly artificial documents.
        self.small()
        _, book = roster.inventory(self.root, 1)
        for entry in book.values():
            entry["source"] = plan.EXPERIMENT
            entry["exposure"] = {
                "basis": {"files": {k: "dummy" for k in plan.FILES}},
                "choices": {},
            }
        roster.arrange(book, 1)
        for field in ("integrated.gds", "calibration.txt"):
            changed = deepcopy(book)
            changed["d1-base-four"]["exposure"]["basis"]["files"][field] = "different"
            with self.assertRaises(ValueError):
                roster.arrange(changed, 1)

    def test_windows_and_specification(self):
        exercise.prepare(self.root, ndevices=1)
        _, book = roster.inventory(self.root, 5)
        for entry in book.values():
            if entry["condition_id"] == "hot":
                entry["temperature_c"] = 29
        with self.assertRaisesRegex(ValueError, "overlap"):
            roster.arrange(book, 1)
        (self.root / "raw").mkdir()
        with self.assertRaisesRegex(ValueError, "before"):
            roster.freeze(self.root, 10)

    def test_order_digest_and_changed_plan(self):
        pin = self.small()
        with self.assertRaisesRegex(ValueError, "external"):
            roster.reopen(self.root, "0" * 64)
        exercise.acquire(self.root, pin, exceptions=False, reversed_time=True)
        with self.assertRaisesRegex(ValueError, "order"):
            evidence.close(self.root, pin)
        self.assertFalse((self.root / "outcomes.json").exists())
        lock, _ = roster.paths(self.root, "d1-base-four")
        lock.write_bytes(lock.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "roster"):
            roster.reopen(self.root, pin)

    def test_outcomes_and_omissions(self):
        pin = self.small()
        exercise.acquire(self.root, pin, exceptions=False)
        key = "d1-base-four"
        path = self.root / "exceptions.json"

        def change(reason):
            path.write_bytes(line({key: reason}))

        change({"kind": "absent", "reason": "no run"})
        with self.assertRaisesRegex(ValueError, "hidden"):
            evidence.close(self.root, pin)
        change({"kind": "interrupted", "reason": "claim"})
        with self.assertRaisesRegex(ValueError, "withhold"):
            evidence.close(self.root, pin)
        path.write_bytes(line({}))
        end = evidence.close(self.root, pin)
        with self.assertRaisesRegex(ValueError, "already present"):
            evidence.close(self.root, pin)
        with self.assertRaisesRegex(ValueError, "external"):
            evidence.score(self.root, pin, "0" * 64)
        result = evidence.score(self.root, pin, end)
        record = result["rows"][0]["bit"]
        self.assertEqual(record["joint"]["strict_reversal_counts"], [1])
        self.assertGreater(record["forecast_total_excess_fs"][0], 0)
        event = self.root / "raw" / key / "events.jsonl"
        lines = event.read_bytes().splitlines(keepends=True)
        event.write_bytes(b"".join(lines[:-1]))
        with self.assertRaisesRegex(ValueError, "unfinished"):
            evidence.score(self.root, pin, end)
        change({"kind": "interrupted", "reason": "missing footer"})
        with self.assertRaisesRegex(ValueError, "withhold"):
            evidence.rebuild(self.root, pin)

    def test_only_missing(self):
        pin = self.small()
        (self.root / "raw").mkdir()
        known, _ = roster.reopen(self.root, pin)
        path = self.root / "exceptions.json"
        data = {k: {"kind": "absent", "reason": "no fixture"} for k in known["plans"]}
        path.write_bytes(line(data))
        end = evidence.close(self.root, pin)
        result = evidence.score(self.root, pin, end)
        a = result["by_condition_and_probe"][0]["bit"]
        self.assertEqual(a["strict_reversed_pairs"], [0, 6])
        self.assertEqual(a["strict_winner_switches"], [0, 1])
        data["d1-base-four"]["reason"] = "different explanation"
        path.write_bytes(line(data))
        with self.assertRaisesRegex(ValueError, "changed outcome"):
            evidence.score(self.root, pin, end)

    def test_screen_veto_and_cost(self):
        entry = {
            "forecast": {"passed": False, "pick": "binary"},
            "lanes": {},
            "method_ps": {},
            "status": "screened",
        }
        record = decision.evaluate(entry, entry)
        self.assertEqual(record["status"], "screened")
        self.assertNotIn("joint", record)
        self.assertEqual(decision.summarize([record])["strict_winner_switches"], [0, 1])
        self.assertIsNone(decision.rail_difference(None, None))
        with self.assertRaisesRegex(ValueError, "unpaired"):
            decision.rail_difference(None, [])
        from ..fourway.catalog import NAMES

        lower = [{key: [1, 2] for key in NAMES}]
        upper = [{key: [2, 4] for key in NAMES}]
        self.assertEqual(decision.rail_difference(upper, lower)["signed"], [-3, 0])
