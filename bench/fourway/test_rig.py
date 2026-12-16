"""Positive and negative tests for the stopped-clock acquisition procedure."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from ..model import dumps, loads
from ..recording import line
from . import analysis, capture, catalog, fixture, plan


class Trials(unittest.TestCase):
    def test_corpus(self):
        table = catalog.read()["vectors"]
        self.assertEqual(len(table), 851)
        self.assertEqual(sum(r["group"] == "shared" for r in table.values()), 818)
        self.assertEqual([table[k]["r"] for k in catalog.ALIASES], [26, 28, 140])
        self.assertEqual(sum(t["group"] == "reference" for t in table.values()), 32)

    def test_cost(self):
        self.assertEqual(
            analysis.regret({"p": [900, 1000], "q": [1100, 1200]}, "p"), [0, 0]
        )
        self.assertEqual(
            analysis.regret({"p": [900, 1000], "q": [1100, 1200]}, "q"), [100, 300]
        )
        self.assertIsNone(analysis.regret({"p": [700, 800], "q": None}, "p"))
        self.assertEqual(
            analysis.regret({"p": [900, 1100], "q": [1000, 1200]}, "p"), [0, 100]
        )

    def test_injections(self):
        for failure in ("preload", "control", "repeat", "extra_edge"):
            with self.subTest(failure=failure), TemporaryDirectory() as td:
                base = Path(td) / "run"
                with self.assertRaises(ValueError):
                    fixture.exercise(base, "exchange4", True, failure)
                events = base / "raw/events.jsonl"
                self.assertTrue(events.is_file())
                self.assertNotIn(b'"complete":', events.read_bytes())
                self.assertFalse((base / "analysis.json").exists())

    def test_replay(self):
        with TemporaryDirectory() as td:
            base = Path(td) / "sample"
            report = fixture.exercise(base, "four", True)
            self.assertEqual(len(report["events"]), 116)
            self.assertIs(report["origin_verified"], False)
            self.assertIs(report["eligible_for_training"], False)
            for out in report["summary"].values():
                self.assertEqual(out["bit"]["status"], "agrees")
                self.assertEqual(out["byte"]["status"], "reverses")
                self.assertGreater(out["byte"]["regret_ps"][0], 0)
                self.assertEqual(len(out["two_copies_minus_idle_pj"]), 3)
            plan_file = base / "plan.json"
            pin = (base / "pin.txt").read_text().strip()
            args = (plan_file, base / "procedure.txt", pin, base / "raw")
            with self.assertRaises(ValueError):
                capture.replay(*args, "0" * 64)
            changed = next((base / "raw").glob("*.csv"))
            changed.write_bytes(changed.read_bytes() + b"\n")
            with self.assertRaises(ValueError):
                capture.replay(*args, report["final_digest"])

    def test_operator_freeze(self):
        with TemporaryDirectory() as td:
            base = Path(td) / "test"
            f, file, procedure, pin = fixture.prepare(base, "four", False)
            settings = loads((base / "settings.json").read_bytes())
            folder = base / "integration"
            folder.mkdir()
            for i, name in enumerate(plan.FILES):
                (folder / name).write_text(f"Artificial unit test {i}\n")
            cfg = procedure.read_bytes()
            row = {
                "control_fs": 1300000,
                "lanes_fs": [
                    2500000,
                    2400000,
                    2400000,
                    2500000,
                    1700000,
                    2600000,
                    2600000,
                    1700000,
                ],
            }
            proposal = {
                "pick": "binary",
                "corners": dict.fromkeys(("ff", "tt", "ss"), row),
            }
            pred = {
                "basis": plan.binding(settings, cfg, folder),
                "choices": {
                    k: {"bit": proposal, "byte": proposal} for k in f["selected"]
                },
            }
            (folder / "predictions.json").write_bytes(line(pred))
            signed = plan.build(settings, cfg, folder)
            self.assertFalse(signed["authorizes_operation"])
            self.assertTrue(
                signed["exposure"]["screens"][catalog.ALIASES[0]]["bit"]["passed"]
            )
            with self.assertRaises(ValueError):
                fixture.Fixture(signed)
            row["control_fs"] = 1700000
            self.assertFalse(plan.check_order("four", settings, proposal)["passed"])
            row["control_fs"] = 1300000
            (folder / "timing.rpt").write_text("different result")
            with self.assertRaises(ValueError):
                plan.build(settings, cfg, folder)
            # The original fixture stays bound to the original evidence class.
            self.assertEqual(dumps(f), dumps(plan.resolve(file, procedure, pin)))
