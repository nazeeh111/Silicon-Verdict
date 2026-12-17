"""Counterexamples for private commands, complete-case bias and timing bounds."""

import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from firmware import fourway

from ..fourpair import roster
from ..fourway import plan as broadcast
from ..model import loads, sha
from ..recording import line
from . import capture, cohort, exercise, plan, score


def forecasts(settings):
    costs = {}
    for i, key in enumerate(settings["selected"]):
        costs[key] = {
            v: {
                "lanes_fs": [
                    z * 1000 for z in (1700, 1300, 1350, 1720, 2490, 2100, 2150, 2500)
                ],
                "control_fs": 1000000 + i * 1000,
            }
            for v in plan.VIEWS
        }
    return {"order": ["signed", "direct", "skew", "binary"], "costs": costs}


class Witness(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "lab"

    def test_inclusive_max(self):
        self.assertEqual(
            score.maximum([["left_censored", None, 4100], ["bracketed", 1200, 1400]]),
            ["bracketed", 1200, 4100],
        )
        self.assertEqual(
            score.maximum([["left_censored", None, 1000]]),
            ["left_censored", None, 1000],
        )
        for reason in (
            "mixed_repeats",
            "right_censored",
            "overlapping_levels",
            "nonmonotonic",
        ):
            self.assertEqual(
                score.maximum([["bracketed", 800, 1000], [reason, 1200, 1600]])[0],
                "unresolved",
            )

    def test_screen_checks_every_copy(self):
        original = exercise.config("four")
        record = forecasts(original)
        self.assertTrue(plan.screen(original, record)["passed"])
        for attack in ("clearance", "order", "sweep", "deleted", "non_integer"):
            variant = deepcopy(record)
            cfg = deepcopy(original)
            label = cfg["selected"][0]
            if attack == "clearance":
                # Slowest copy is still fine. The other lacks clearance at one corner.
                variant["costs"][label]["ff"]["control_fs"] = 1240000
            if attack == "order":
                variant["costs"][label]["ss"]["lanes_fs"][1] = 1660000
            if attack == "sweep":
                cfg["sweep_ps"] = cfg["sweep_ps"][2:]
            if attack == "deleted":
                del variant["costs"][label]
            if attack == "non_integer":
                variant["costs"][label]["ff"]["lanes_fs"][3] = True
            if attack in ("non_integer", "deleted"):
                with self.assertRaises(ValueError):
                    plan.screen(cfg, variant)
            else:
                self.assertFalse(plan.screen(cfg, variant)["passed"], attack)

    def test_external_binding_only(self):
        # Placeholder strings test identity checks only. No operation or
        # observation is performed under an external declaration.
        pack = self.root / "integration"
        pack.mkdir(parents=True)
        for item in broadcast.FILES:
            (pack / item).write_text("artificial " + item)
        cfg = exercise.config("four")
        procedure = self.root / "procedure.txt"
        procedure.write_bytes(exercise.PROCEDURE)
        declaration = {
            "basis": plan.basis(cfg, exercise.PROCEDURE, pack),
            "choices": {k: forecasts(cfg) for k in plan.ENDPOINTS},
        }
        target = pack / "predictions.json"
        roster.write(target, declaration)
        test = plan.build(cfg, exercise.PROCEDURE, pack)
        self.assertFalse(test["authorizes_operation"])
        file = self.root / "plan.json"
        pin = roster.write(file, test)
        self.assertEqual(plan.resolve(file, procedure, pin)["source"], plan.EXPERIMENT)
        with self.assertRaisesRegex(ValueError, "fixture"):
            exercise.Rig(test, 0)
        declaration["basis"]["monitor_policy"] = "broadcast"
        target.write_bytes(line(declaration))
        with self.assertRaisesRegex(ValueError, "binding"):
            plan.resolve(file, procedure, pin)

    def test_corrupt_attempt(self):
        registered = exercise.prepare(self.root, False)
        record, items = cohort.reopen(self.root, registered)
        key = record["blocks"][0]["sequence"][0]
        unit = exercise.Rig(items[key], 0, "monitor")
        path = self.root / "raw" / key
        with self.assertRaisesRegex(ValueError, "reference or disabled"):
            capture.collect(
                unit, *roster.paths(self.root, key), record["plans"][key], path
            )
        self.assertTrue(unit.isolated())
        roster.write(
            self.root / "exceptions.json",
            {
                k: {
                    "kind": "interrupted" if k == key else "absent",
                    "reason": "injected error",
                }
                for k in items
            },
        )
        end = cohort.close(self.root, registered)
        report = cohort.compare(self.root, registered, end)
        self.assertEqual(
            report["by_condition"]["example"]["bit"]["strict_reversed_pairs"], [0, 6]
        )
        self.assertEqual(report["observations"], {})
        first = path / "000000.csv"
        first.write_bytes(first.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "trace"):
            cohort.compare(self.root, registered, end)

    def test_reject_broadcast(self):
        pin = exercise.prepare(self.root, False)
        info, plans = cohort.reopen(self.root, pin)
        key = next(iter(plans))
        file, doc = roster.paths(self.root, key)
        with self.assertRaises(ValueError):
            broadcast.resolve(file, doc, info["plans"][key])
        shared = next(iter(plans[key]["profile"]["arms"].values()))
        command = capture.command("four", shared, 15)
        self.assertEqual(fourway.decode("four", command)[4:], (3, 1))
        with self.assertRaises(ValueError):
            cohort.freeze(self.root, -1)
        fake = dict(shared, bit=7)
        fake_plan = deepcopy(plans[key])
        fake_plan["profile"]["arms"][fake_plan["selected"][0]] = fake
        file.write_bytes(line(fake_plan))
        with self.assertRaisesRegex(ValueError, "different reader"):
            plan.resolve(file, doc, sha(file))
        with self.assertRaisesRegex(ValueError, "precommitment|different reader"):
            cohort.reopen(self.root, pin)

    def test_complete_exercise(self):
        lock = exercise.demo(self.root)
        data = loads((self.root / "result.json").read_bytes())
        self.assertEqual(lock, json.loads((plan.HOME / "example.json").read_bytes()))
        self.assertFalse(
            data["authorizes_operation"]
            or data["eligible_for_training"]
            or data["physical_admission"]
        )
        trial = data["comparisons"][0]
        self.assertEqual(trial["bit"]["endpoint_decisions"], ["agreement", "agreement"])
        self.assertEqual(
            trial["byte"]["endpoint_decisions"], ["agreement", "contradiction"]
        )
        self.assertEqual(trial["byte"]["joint"]["strict_reversal_counts"], [0])
        self.assertEqual(trial["byte"]["forecast_total_excess_fs"], [944000, 1456000])
        count = 0
        for rec in cohort.recipes(self.root, lock["roster"]):
            count += 1
            if "packet" in rec:
                self.assertEqual(rec["reset_then_commands"][1], (19, 1))
            self.assertFalse(rec["authorizes_operation"])
        self.assertEqual(count, 324)
        for report in data["observations"].values():
            self.assertEqual(len(report["rail"]), 10)
            self.assertEqual(
                report["bit"]["by_probe"][plan.probes()[-1]]["8"][0], "left_censored"
            )
        with self.assertRaisesRegex(ValueError, "external"):
            cohort.compare(self.root, lock["roster"], "0" * 64)
        journal = self.root / "raw" / trial["runs"][0] / "events.jsonl"
        rows = journal.read_bytes().splitlines(keepends=True)
        journal.write_bytes(b"".join(rows[:-1]))
        with self.assertRaisesRegex(ValueError, "complete recording"):
            cohort.interrupted(
                journal.parent,
                cohort.reopen(self.root, lock["roster"])[1][journal.parent.name],
                sha(roster.paths(self.root, journal.parent.name)[0]),
            )
