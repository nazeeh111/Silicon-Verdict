"""Exercise matched plans, instrument controls, censoring and injected readout changes."""

import tempfile
import unittest
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path

from bench.model import digest

from . import analysis, collect, fixture, paired
from . import protocol as p


def settings(**changes):
    return {**fixture.settings(), "preload_comparison": paired.SETTING, **changes}


class Matched(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = p.plan(settings())
        cls.cfg = cls.plan["config"]

    def test_control_plan_unchanged(self):
        original = p.canonical(p.plan(fixture.settings()))
        self.assertEqual(
            digest(original),
            "bcad66193568134d2b661e7fc6407d1b3f0fd53b702259ff57a3e4d5375d3f60",
        )
        self.assertEqual(len(self.plan["events"]), 602)
        self.assertEqual(len(self.plan["procedure"]), 60)
        self.assertEqual(
            digest(p.canonical(self.plan)),
            "6ee2dfeb469e10e589ed5735f1dd43f9ebfdedbcac513c3155a20b2edfef5e31",
        )
        for value in (False, None, "original", "manual"):
            with self.assertRaises(ValueError):
                p.plan(settings(preload_comparison=value))
        with self.assertRaises(ValueError):
            p.plan(settings(sample_count=194, repeats=15))
        with self.assertRaises(ValueError):
            p.plan(settings(source=p.DECLARED))

    def test_order(self):
        x = settings(repeats=6)
        events = list(p.schedule(x, p.select(1)))
        samples = [r for r in events if r[0] == "sample"]
        blocks = defaultdict(dict)
        for i in range(0, len(samples), 3):
            group = samples[i : i + 3]
            self.assertEqual(len({(idx, rep, t) for _, idx, _, rep, t in group}), 1)
            programs = [(ev[3], ev[4], *p.trial(ev)) for ev in group]
            self.assertEqual(len({item[:3] for item in programs}), 1)
            rep, t, index, _ = programs[0]
            series = [item[3] for item in programs]
            self.assertEqual(set(series), set(paired.POLICIES))
            blocks[t, index][rep] = series
        self.assertEqual(len(blocks), 80)
        for orders in blocks.values():
            for j in range(0, 6, 2):
                self.assertEqual(orders[j], orders[j + 1][::-1])
            for j in range(3):
                self.assertEqual({orders[k][j] for k in range(6)}, set(paired.POLICIES))
                self.assertEqual(
                    set(Counter(orders[k][j] for k in range(6)).values()), {2}
                )

    def test_rebind(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "proposed"
            for category in ("word", "order", "script", "mask", "provenance"):
                plan = deepcopy(self.plan)
                test = plan["comparison"]
                case = test["cases"]["253"]["applied"]
                if category == "word":
                    case["q"] ^= 1
                if category == "mask":
                    case["targets"]["default"]["visible"].clear()
                if category == "order":
                    plan["events"][62:64] = plan["events"][62:64][::-1]
                if category == "script":
                    plan["procedure"]["applied.253"] = plan["procedure"]["original.253"]
                if category == "provenance":
                    test["selection_sha256"] = "0" * 64
                body = p.canonical(plan)
                path.write_bytes(body)
                with self.subTest(category=category), self.assertRaises(ValueError):
                    p.open_plan(path, digest(body))

    def test_seen_operand_and_clock(self):
        row = ["sample", 253, "applied.addition", 0, 47000]
        csv = fixture.make_trace(self.cfg, row)
        view = collect.observe(row, self.plan, csv)
        self.assertEqual(view["target_failed"], [True, False])
        self.assertAlmostEqual(view["rail_pj"], 21.1575)
        self.assertEqual(view["clock_ps"], [46460.0, 47540.0])
        self.assertEqual(
            digest(p.action(row)["steps"].encode()),
            self.plan["procedure"]["applied.253"],
        )
        for label in (
            "addition",
            "coupled.addition",
            "applied.bypass",
            "applied.addition_held",
        ):
            with self.subTest(branch=label), self.assertRaises(ValueError):
                collect.observe(["sample", 253, label, 0, 47000], self.plan, csv)
        for label in (
            "applied.other",
            "original.addition",
            "coupled.",
            "unknown.addition",
        ):
            with self.assertRaises(ValueError):
                p.action(["sample", 253, label, 0, 47000])

    def test_counterbalanced_summary(self):
        config = settings(sample_count=0)
        config["calibration"]["energy"] = None
        plan = p.plan(config)
        rows = []
        for j, event in enumerate(plan["events"]):
            row = {"event": event, "index": j}
            if event[0] == "sample":
                index, policy = p.trial(event)
                period = event[4]
                thresholds = {
                    "original": (44000, 56000),
                    "coupled": (50000, 50000),
                    "applied": (56000, 44000),
                }[policy]
                failures = [index % 4 == 1 and period < level for level in thresholds]
                row.update(
                    reference=0,
                    rail_pj=None,
                    clock_ps=[period - 50, period + 50],
                    target_failed=failures,
                    word_xor=list(map(int, failures)),
                )
            rows.append(row)
        summary = analysis.summarize(plan, rows)
        self.assertIs(summary["physical_claim"], False)
        self.assertEqual(summary["source"], p.SIM)
        x = summary["contrasts"]["applied_minus_original"]["253"]
        self.assertEqual(x["endpoints"]["selected"]["gap_change_ps"], [11800, 40200])
        self.assertTrue(x["endpoints"]["selected"]["order_changed"])
        self.assertEqual(
            x["selected_by_lane"][0], {"fail_fail": 2, "pass_pass": 2, "pass_fail": 4}
        )
        self.assertEqual(x["retention_check"], "retention_alias")
        self.assertIsNone(x["rail"]["addition"])
        rows[80], rows[81] = rows[81], rows[80]
        with self.assertRaises(ValueError):
            analysis.summarize(plan, rows)

    def test_endpoints(self):
        for i in ("253", "261"):
            cases = self.plan["comparison"]["cases"][i]
            for label, expected in (
                ("original", False),
                ("coupled", False),
                ("applied", True),
            ):
                self.assertTrue(
                    all(
                        x["all_visible"] == expected
                        for x in cases[label]["targets"].values()
                    )
                )
        self.assertEqual(paired.difference([None, 19], [10, 40]), [None, 9])
        self.assertEqual(paired.difference([20, None], [10, 19]), [1, None])
        self.assertIsNone(paired.difference([8, 9], None))
        self.assertIsNone(paired.direction([0, 3]))
        self.assertEqual(paired.direction([None, -1]), -1)
        self.assertIsNone(paired.rail_shift(None, None))
        with self.assertRaises(ValueError):
            paired.rail_shift(None, {})
        one = {
            "event": ["sample", 253, "addition", 0, 1],
            "target_failed": [False, True],
        }
        two = {**one, "target_failed": [True, False]}
        self.assertEqual(
            paired.matched_readings([one], [two]), [{"pass_fail": 1}, {"fail_pass": 1}]
        )
        with self.assertRaises(ValueError):
            paired.matched_readings([one, one], [two])
        with self.assertRaises(ValueError):
            analysis.summarize(self.plan, [])


if __name__ == "__main__":
    unittest.main()
