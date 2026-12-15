"""Independent answers, missing runs and attempts to change the crossover population."""

import tempfile
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path

from ..mixed import fixture, plan
from ..model import digest, loads, sha
from ..recording import line
from . import analysis, practice, report, roster


class Matching(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "exam"

    def test_calendar(self):
        seed = 100
        pin = practice.prepare(self.root, devices=4)
        data, plans = roster.reopen(self.root, pin)
        for k in ("hot", "base"):
            top = [
                plans[x["sequence"][0]]["layout"]
                for x in data["blocks"]
                if x["condition"] == k
            ]
            self.assertEqual(Counter(top), {"mixed": 2, "swapped": 2})
        sample = roster.assign(plans, seed)
        self.assertEqual(
            sample, roster.assign(dict(reversed(list(plans.items()))), seed)
        )
        self.assertNotEqual(sample["blocks"], roster.assign(plans, seed + 1)["blocks"])
        for key, value in [
            ("lab_id", "elsewhere"),
            ("repeats", 3),
            ("source", plan.EXPERIMENT),
            ("temperature_c", 26),
            ("procedure", "00"),
        ]:
            altered = deepcopy(plans)
            altered["base-0-mixed"][key] = value
            with self.assertRaises(ValueError):
                roster.assign(altered, seed)
        plans.pop("hot-3-mixed")
        with self.assertRaisesRegex(ValueError, "rectangle"):
            roster.assign(plans, seed)
        with self.assertRaises(FileExistsError):
            roster.freeze(self.root, seed)
        with self.assertRaisesRegex(ValueError, "external"):
            roster.reopen(self.root, "0" * 64)
        roster.paths(self.root, "base-2-swapped")[1].write_bytes(b"changed")
        with self.assertRaises(ValueError):
            roster.reopen(self.root, pin)

    def test_overlapping_environments(self):
        with self.assertRaisesRegex(ValueError, "overlapping"):
            practice.prepare(
                self.root, devices=1, conditions=(("base", 25), ("hot", 29))
            )

    def test_entire_catalog(self):
        table = {}
        for family in ("filter", "product"):
            for layout in roster.ORDER:
                cfg = fixture.settings(layout, family, all_cases=True)
                table[cfg["run_id"]] = plan.build(cfg, b"test")
        result = roster.assign(table, 101)
        self.assertEqual(sum(len(x) for x in result["populations"].values()), 306)
        tag = table["offline-swapped-filter"]["profile"]["arms"]["filter-target"]
        tag["launch"] += 1
        with self.assertRaisesRegex(ValueError, "stimulus"):
            roster.assign(table, 101)

    def test_hidden_plan(self):
        pin = practice.prepare(self.root, devices=1)
        (self.root / "plans" / "base-0-swapped" / "settings-old.json").write_bytes(
            b"{}"
        )
        with self.assertRaisesRegex(ValueError, "unexpected"):
            roster.reopen(self.root, pin)

    def test_interruption(self):
        pin = practice.prepare(
            self.root, devices=1, energy=False, conditions=(("base", 25),)
        )
        stopped = "base-0-swapped"
        end = practice.record(self.root, pin, stop=stopped)
        result = report.score(self.root, pin, end)
        self.assertEqual(result["runs"], {"interrupted": 1, "complete": 1})
        self.assertEqual(result["rows"][0]["transition"], "unresolved")
        summary = result["by_condition"][0]
        self.assertIsNone(summary["mixed"]["mean_enabled_difference_pj"])
        self.assertIsNone(summary["assignment_switch"]["bootstrap_95"])
        self.assertEqual(summary["assignment_switch"]["all_eligible_bounds"], [0, 1])
        path = self.root / "raw" / stopped / "000000.csv"
        path.write_bytes(path.read_bytes() + b"0,0\n")
        with self.assertRaisesRegex(ValueError, "partial trace"):
            report.score(self.root, pin, end)

    def test_pair(self):
        pin = practice.prepare(self.root, devices=1)
        end = practice.record(self.root, pin)
        score = report.score(self.root, pin, end)
        self.assertEqual(score["source"], "offline_fixture")
        self.assertFalse(score["origin_verified"] or score["eligible_for_training"])
        self.assertEqual(score["runs"], {"complete": 4})
        self.assertEqual(len(score["rows"]), 2)
        for row in score["rows"]:
            self.assertEqual(row["transition"], "switch")
            self.assertEqual(row["prediction"], "reverses")
            mixed = row["mixed"]
            self.assertEqual(
                mixed["observed"], "learned" if row["condition"] == "base" else "signed"
            )
            self.assertEqual(
                mixed["worst_copy_regret_ps"],
                [0, 0] if row["condition"] == "base" else [244, 1256],
            )
            delta = mixed["rail"]["first_minus_second_pj"]
            self.assertAlmostEqual(delta[0], -0.306)
            self.assertAlmostEqual(delta[1], -0.106)
            # Subtracting two active-minus-idle intervals counts the same
            # idle uncertainty twice. The paired width is exactly half.
            pair = mixed["rail"]["active_minus_idle_pj"]
            naive = analysis.subtract(pair["learned"], pair["signed"])
            self.assertAlmostEqual(naive[1] - naive[0], 2 * (delta[1] - delta[0]))
        self.assertEqual(
            [x["transition"] for x in score["across_conditions"]], [{"switch": 1}] * 2
        )
        self.assertEqual(
            score["by_condition"][0]["mean_change_in_worst_copy_gap_ps"], [488, 2512]
        )
        self.assertEqual(
            score["by_condition"][1]["mean_change_in_worst_copy_gap_ps"], [-2512, -488]
        )
        with self.assertRaises(ValueError):
            report.score(self.root, pin, "0" * 64)
        raw = self.root / "outcomes.json"
        items = loads(raw.read_bytes())
        saved = deepcopy(items)
        del items["results"]["hot-0-mixed"]
        raw.write_bytes(line(items))
        with self.assertRaisesRegex(ValueError, "extra run"):
            report.score(self.root, pin, sha(raw))
        saved["results"]["base-0-mixed"] = {"kind": "absent", "reason": "skipped"}
        raw.write_bytes(line(saved))
        with self.assertRaisesRegex(ValueError, "unlisted"):
            report.score(self.root, pin, sha(raw))
        data, plans = roster.reopen(self.root, pin)
        key = "base-0-swapped"
        partial = (self.root / "raw" / key, plans[key], data["plans"][key])
        events = partial[0] / "events.jsonl"
        with self.assertRaisesRegex(ValueError, "withheld"):
            report.partial(*partial)
        events.write_bytes(b"".join(events.read_bytes().splitlines(keepends=True)[:-1]))
        with self.assertRaisesRegex(ValueError, "replayable"):
            report.partial(*partial)

    def test_meter(self):
        pin = practice.prepare(self.root, devices=2, conditions=(("base", 25),))
        _, plans = roster.reopen(self.root, pin)
        for key, value in (("rail", "io"), ("start_ps", -100), ("stop_ps", 5500)):
            altered = deepcopy(plans)
            for layout in roster.ORDER:
                f = altered["base-1-" + layout]
                f["calibration"]["energy"][key] = value
                plan.profile({k: f[k] for k in plan.SETTINGS.split()})
            with self.assertRaisesRegex(ValueError, "different grid"):
                roster.assign(altered, 12)

    def test_disallowed_continuation(self):
        pin = practice.prepare(self.root, devices=1, conditions=(("base", 25),))
        register, plans = roster.reopen(self.root, pin)
        name = "base-0-mixed"
        f = plans[name]
        published = register["plans"][name]
        folder = self.root / "raw" / name
        folder.mkdir(parents=True)
        log = folder / "events.jsonl"
        events = list(plan.sequence(f))
        recording = line(plan.metadata(f, published))
        stamp = [1000, 25, "2026-12-15T00:00:00Z"]
        trace = folder / "000000.csv"
        trace.write_bytes(fixture.waveform(events[0][-1], False))

        def append(body, **fields):
            return body + line(
                dict(fields, previous=digest(body.splitlines(keepends=True)[-1]))
            )

        recording = append(recording, index=0, event=events[0], before=stamp)
        recording = append(recording, trace=sha(trace))
        failed = append(recording, after=stamp, isolated=False)
        log.write_bytes(failed)
        report.partial(folder, f, published)
        log.write_bytes(append(failed, index=1, event=events[1], before=stamp))
        with self.assertRaisesRegex(ValueError, "continued after failed isolation"):
            report.partial(folder, f, published)
        correct = append(recording, after=stamp, isolated=True)
        log.write_bytes(append(correct, index=1, event=events[1], before=stamp))
        report.partial(folder, f, published)
        trace.write_bytes(fixture.waveform(events[0][-1], False, third=True))
        broken = append(
            b"".join(recording.splitlines(keepends=True)[:-1]), trace=sha(trace)
        )
        broken = append(broken, after=stamp, isolated=True)
        log.write_bytes(broken)
        report.partial(folder, f, published)
        log.write_bytes(append(broken, index=1, event=events[1], before=stamp))
        with self.assertRaisesRegex(ValueError, "two clock pulses"):
            report.partial(folder, f, published)

    def test_joint_support(self):
        rows = []
        for i, (x, y) in enumerate(
            [
                (True, True),
                (True, True),
                (False, False),
                (False, False),
                (None, True),
                (False, None),
            ]
        ):
            for label, change in (("base", x), ("hot", y)):
                rows.append(
                    {
                        "family": "product",
                        "arm": "target",
                        "lot": "a",
                        "lab": "b",
                        "die": str(i),
                        "tag": "x",
                        "condition": label,
                        "observed_switch": change,
                        "eligible": True,
                    }
                )
        summary = analysis.interaction(rows)[0]
        self.assertEqual(summary["status_change"]["resolved"], 4)
        self.assertEqual(summary["status_change"]["count"], 0)
        self.assertEqual(summary["both_switch"], 2)
        self.assertEqual(summary["neither_switch"], 2)
        self.assertEqual(summary["paired_difference"], 0)
        self.assertEqual(summary["all_eligible_difference_bounds"], [0, 1 / 3])
        rows[1]["observed_switch"] = False
        summary = analysis.interaction(rows)[0]
        self.assertEqual(summary["status_change"]["count"], 1)
        self.assertEqual(summary["a_only"], 1)
        self.assertEqual(summary["paired_difference"], -0.25)
        self.assertEqual(summary["all_eligible_difference_bounds"], [-1 / 6, 1 / 6])

    def test_bad_order(self):
        blocks = [
            {"lot": "a", "die": "d", "sequence": pair}
            for pair in (["b", "a"], ["c", "d"])
        ]
        times = {"b": (1, 3), "a": (4, 6), "c": (7, 9), "d": (10, 11)}
        report.check_times(blocks, times)
        for case in (
            {"a": (0, 1)},
            {"a": (3, 5)},
            {"a": (4, 8)},
            {"b": (2, 3), "a": (13, 16)},
        ):
            with self.assertRaises(ValueError):
                report.check_times(blocks, dict(times, **case))

    def test_forecast_and_observation(self):
        first = {
            "eligible": True,
            "forecast": "x",
            "observed": "x",
            "observed_gap_ps": [-4, -3],
        }
        second = dict(first, forecast="y")
        self.assertEqual(analysis.matched(first, second)["prediction"], "reverses")
        second.update(observed="y")
        self.assertEqual(analysis.matched(first, second)["prediction"], "agrees")
        second.update(eligible=False, observed=None)
        self.assertEqual(analysis.matched(first, second)["transition"], "screened")
        self.assertIsNone(analysis.matched(first, second)["observed_switch"])


if __name__ == "__main__":
    unittest.main()
