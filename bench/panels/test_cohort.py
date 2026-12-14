"""Censoring, pairing and selective removal controls for the campaign reader."""

import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from ..model import digest, loads
from . import archive, cohort, estimates, plan, practice


class TestStudy(unittest.TestCase):
    def test_rehearsal(self):
        with TemporaryDirectory() as t:
            root = Path(t) / "demo"
            result = practice.demo(root)
            self.assertEqual(result["runs"], 12)
            self.assertEqual(result["source"], plan.EXAMPLE)
            self.assertFalse(
                result["origin_verified"] or result["eligible_for_training"]
            )
            hot, nominal, *_ = result["strata"]
            self.assertEqual(hot["primary"]["among_resolved"], 0.4)
            self.assertEqual(hot["primary"]["all_eligible_bounds"], [2 / 6, 3 / 6])
            self.assertEqual(nominal["primary"]["all_eligible_bounds"], [0, 1 / 6])
            self.assertEqual(len(hot["primary"]["leave_one_out"]), 6)
            self.assertIsNotNone(hot["primary"]["bootstrap_95"])
            self.assertTrue(
                all(
                    r["planned"] == 6 and r["outcomes"]["switches"] == 2
                    for r in result["within_device"]
                )
            )
            final = root / "outcomes.json"
            doc = loads(final.read_bytes())
            pin = result["roster"]
            with self.assertRaisesRegex(ValueError, "before acquisition"):
                cohort.freeze(root)
            with self.assertRaisesRegex(ValueError, "public roster"):
                cohort.score(root, "0" * 64, result["outcomes"])

            def rewrite(change):
                proposed = deepcopy(doc)
                change(proposed["results"])
                raw = archive.line(proposed)
                final.write_bytes(raw)
                cohort.score(root, pin, digest(raw))

            with self.assertRaisesRegex(ValueError, "missing or extra"):
                rewrite(lambda d: d.pop("demo6-hot"))
            with self.assertRaisesRegex(ValueError, "unlisted"):
                rewrite(
                    lambda d: d.update(
                        {"demo1-hot": {"kind": "absent", "reason": "unknown"}}
                    )
                )
            with self.assertRaisesRegex(ValueError, "completed run withheld"):
                rewrite(
                    lambda d: d.update(
                        {
                            "demo1-hot": {
                                "kind": "interrupted",
                                "inventory": "0" * 64,
                                "reason": "x",
                            }
                        }
                    )
                )
            with self.assertRaisesRegex(ValueError, "published archive"):
                rewrite(lambda d: d["demo1-hot"].update(end="0" * 64))
            with self.assertRaisesRegex(ValueError, "partial evidence"):
                rewrite(lambda d: d["demo5-nominal"].update(inventory="0" * 64))
            with self.assertRaisesRegex(ValueError, "missing reason"):
                rewrite(lambda d: d["demo6-hot"].update(reason=""))

    def test_coverage(self):
        frame = {}
        for i in [1, 2]:
            for condition in ["hot", "nominal"]:
                f = plan.build(practice.row(i, condition), b"plan")
                frame[f["run_id"]] = f
        self.assertEqual(len(cohort.design(frame)["subjects"]), 2)
        for replacement in [
            {"condition_id": "hot"},
            {"temperature_c": 29},
            {"lab_id": "other"},
            {"procedure": "b" * 64},
            {"device_id": "virtual2"},
            {"selected": ["compiler-target"]},
        ]:
            changed = deepcopy(frame)
            changed["demo1-nominal"].update(replacement)
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                cohort.design(changed)
        frame.pop("demo1-hot")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            cohort.design(frame)

    def test_pairing(self):
        first = {
            "lot": "A",
            "lab": "L",
            "die": "D",
            "tag": "T",
            "methods": ["one", "two"],
            "condition": "0",
            "status": "agrees",
            "forecast": "one",
        }
        second = dict(first, condition="1", forecast="two")
        self.assertEqual(estimates.crossed(first, second), "switches")
        self.assertEqual(
            estimates.crossed(first, dict(second, status="reverses")), "same"
        )
        self.assertEqual(
            estimates.crossed(first, dict(second, status="screened")), "unresolved"
        )
        with self.assertRaisesRegex(ValueError, "unmatched"):
            estimates.crossed(first, dict(second, lot="B"))

    def test_cluster_uncertainty(self):
        rows = [
            {
                "die": str(i),
                "lab": "L",
                "lot": "A",
                "status": "reverses" if i == 0 else "agrees",
                "eligible": True,
            }
            for i in range(6)
        ]
        a = estimates.sensitivity(rows)
        self.assertIsNotNone(a["bootstrap_95"])
        self.assertEqual(
            a["bootstrap_95"], estimates.sensitivity(rows * 30)["bootstrap_95"]
        )
        self.assertIsNone(estimates.sensitivity(rows[:4] * 40)["bootstrap_95"])
        self.assertIsNone(
            estimates.sensitivity([*rows, dict(rows[0], lot="B")])["bootstrap_95"]
        )
        b = estimates.sensitivity(
            [dict(x, status="screened", eligible=False) for x in rows]
        )
        self.assertEqual(b["eligible"], 0)
        self.assertIsNone(b["all_eligible_bounds"])
        self.assertIsNone(b["among_resolved"])
        self.assertIsNone(b["bootstrap_95"])
