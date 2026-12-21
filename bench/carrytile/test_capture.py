"""Clock, paired endpoint, archive and negative controls for stopped acquisition."""

import gzip
import json
import tempfile
import unittest
from pathlib import Path

from bench.model import digest, utc

from . import analysis, collect, fixture, read, scope
from . import protocol as p


class Plan(unittest.TestCase):
    def test_census(self):
        active = p.select(194)
        self.assertEqual(
            sorted(k for i in active for k in p.controls(i).values()), list(range(792))
        )
        self.assertEqual(p.select(1), [249, 253, 257, 261, 85])
        self.assertEqual(len(active), len(set(active)))
        for k in (-1, True, 195, 1.5):
            with self.assertRaises(ValueError):
                p.select(k)
        for index in (2, 4, -3, 793, True):
            with self.assertRaises(ValueError):
                p.controls(index)

    def test_paper(self):
        cases = p.estimates("carrytile", "tt", [253, 261])["cases"]
        flipped = p.estimates("carryfliptile", "tt", [253, 261])["cases"]
        self.assertEqual([x["gap_fs"] for x in cases.values()], [-818985, -571063])
        self.assertEqual([x["gap_fs"] for x in flipped.values()], [-67629, 247511])
        self.assertEqual(
            [x["method"] for x in flipped["253"]["lanes"]], ["neural", "default"]
        )
        self.assertEqual(
            [x["target_bits"] for x in flipped["253"]["lanes"]], [[31], [29]]
        )
        population = []
        for mode in p.MODES:
            for corner in ("ff", "tt", "ss"):
                pool = p.estimates(mode, corner, p.select(194))["cases"]
                population.extend(x["ordinal"] for x in pool.values())
        self.assertEqual(
            [population.count(x) for x in (-1, 0, 1, None)], [1482, 312, 1617, 153]
        )

    def test_schedule(self):
        cfg = fixture.settings()
        events = p.plan(cfg)["events"]
        blocks = [event for event in events if event[0] == "sample"]
        self.assertEqual(len(events), 202)
        self.assertEqual(len(blocks), 160)
        for j in range(0, len(blocks), 4):
            group = blocks[j : j + 4]
            self.assertEqual(len({(e[1], e[3], e[4]) for e in group}), 1)
            self.assertEqual({e[2] for e in group}, set(p.BRANCHES))
        self.assertNotEqual(events, p.plan({**cfg, "seed": 19})["events"])
        with self.assertRaises(ValueError):
            p.plan({**cfg, "source": p.DECLARED})
        for key, value in (
            ("sweep_ps", [40000, 40010]),
            ("scan_hold_ps", 1),
            ("registered_utc", "2024-01-01T00:00:00Z"),
        ):
            with self.assertRaises(ValueError):
                p.plan({**cfg, key: value})

    def test_freeze(self):
        cfg = fixture.settings()
        plan = p.plan(cfg)
        with tempfile.TemporaryDirectory() as root:
            out = Path(root) / "test.json"
            p.write(out, p.canonical(plan))
            tag = digest(out.read_bytes())
            self.assertEqual(plan, p.open_plan(out, tag))
            plan["predictions"]["cases"]["253"]["gap_fs"] = 0
            out.write_bytes(p.canonical(plan))
            for stamp in (tag, digest(out.read_bytes())):
                with self.assertRaises(ValueError):
                    p.open_plan(out, stamp)
            with self.assertRaises(FileExistsError):
                p.write(out, b"")
            with self.assertRaises(ValueError):
                fixture.Fixture({"config": {"source": p.DECLARED}})


class Clock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = fixture.settings()
        cls.plan = p.plan(cls.cfg)
        cls.event = ["sample", 253, "addition", 0, 47000]
        cls.raw = fixture.make_trace(cls.cfg, cls.event)
        cls.csv = [s.split(",") for s in cls.raw.decode("ascii").splitlines()]

    def changed(self, edits):
        rows = [r[:] for r in self.csv]
        for i, j, value in edits:
            rows[i][j] = str(value)
        return ("\n".join(",".join(r) for r in rows) + "\n").encode("ascii")

    def test_pair(self):
        x = collect.observe(self.event, self.plan, self.raw)
        self.assertEqual(x["clock_ps"], [46460.0, 47540.0])
        self.assertEqual(x["word_xor"], [0, 0xC0000001])
        self.assertEqual(x["target_failed"], [False, True])
        self.assertEqual(x["reference"], 0x812D)
        self.assertAlmostEqual(x["rail_pj"], 22.165)
        cfg = fixture.settings(energy=False)
        data = fixture.make_trace(cfg, self.event)
        self.assertIsNone(scope.qualify(data, cfg, self.event)[0].rail_pj)
        with self.assertRaises(ValueError):
            scope.qualify(data, self.cfg, self.event)

    def test_undetectable_pulse(self):
        # Keep every sampled byte identical and inject an extra full pulse
        # during a post-capture read. The register proof explains why this matters.
        bad = self.changed([(i, 1, 1000) for i in range(-210, -183)])
        self.assertEqual(
            [r[7] for r in self.csv],
            [s.split(",")[7] for s in bad.decode().splitlines()],
        )
        with self.assertRaisesRegex(ValueError, "clock or payload"):
            collect.observe(self.event, self.plan, bad)

    def test_mutations(self):
        command = next(i for i, r in enumerate(self.csv) if r[4] == "C1")
        first = next(i for i, r in enumerate(self.csv) if r[1] == "1000")
        bad = [
            [(1, 4, "11")],
            [(2, 2, 0)],
            [(2, 3, 0)],
            [(4, 6, 0)],
            [(5, 6, 1)],
            [(4, 7, "00")],
            [(4, 0, self.csv[3][0])],
            [(4, 0, "NaN")],
            [(command + 1, 4, "00")],
            [(command, 5, "AC")],
            [(first + 2, 1, 0)],
            [(first + 2, 1, 500)],
            [(first + 2, 8, 1170)],
            [(first + 2, 9, "inf")],
            [(first + 2, 1, "nan")],
            [(first + 2, 1, 1300)],
        ]
        for changes in bad:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                collect.observe(self.event, self.plan, self.changed(changes))
        with self.assertRaises(ValueError):
            collect.observe(
                self.event, self.plan, b"\n".join(self.raw.splitlines()[1:])
            )
        with self.assertRaises(ValueError):
            scope.qualify(self.raw, self.cfg, [*self.event[:-1], 53000])

    def test_guard_and_controller(self):
        seq = p.plan(self.cfg)["predictions"]["cases"]["253"]
        event = ["guard", 253, "addition", 0, 125000]
        pre = read.truth(253, "omitted")
        for history in ("omitted", "short", "long", "interrupted"):
            end = read.truth(253, history)
            bad = pre + pre[::-1] + end + end[::-1]
            with self.assertRaisesRegex(ValueError, "invalid capture"):
                scope.digital(bad, event, seq)
        post = bytearray(read.truth(253, "complete"))
        for addr in range(27):
            altered = bytearray(post)
            altered[addr] ^= 1
            bad = pre + pre[::-1] + bytes(altered) + bytes(altered[::-1])
            with self.assertRaises(ValueError):
                scope.digital(bad, event, seq)
        held = ["sample", 253, "addition_held", 0, 47000]
        trace = fixture.make_trace(self.cfg, held)
        _, raw = scope.qualify(trace, self.cfg, held)
        corrupt = bytearray(raw)
        corrupt[54] ^= 1
        corrupt[107] ^= 1
        with self.assertRaisesRegex(ValueError, "held control"):
            scope.digital(bytes(corrupt), held, seq)

    def test_calibration_and_environment(self):
        c = self.cfg
        start = utc(c["registered_utc"])
        env = {"time": "2026-01-02T00:00:00Z", "temperature_c": 25, "voltage_mv": 1000}
        for key, v in (
            ("time", c["registered_utc"]),
            ("temperature_c", 26.1),
            ("voltage_mv", 984),
            ("voltage_mv", True),
        ):
            with self.assertRaises(ValueError):
                collect.checked_environment({**env, key: v}, c, start)
        ref = ["before", None, None, 0, 80000]
        with self.assertRaisesRegex(ValueError, "reference"):
            scope.qualify(fixture.make_trace(c, [*ref[:-1], 82000]), c, ref)


def sample(period, wrong):
    return {
        "clock_ps": [period - 4, period + 4],
        "word_xor": [int(bool(wrong))] * 2,
        "target_failed": [wrong] * 2,
        "event": ["sample", 253, "addition", 0, period],
    }


class Decisions(unittest.TestCase):
    def test_boundaries(self):
        def classify(settings):
            return analysis.interval([sample(k, v) for k, v in settings], 0, "selected")

        self.assertEqual(classify([(20, True), (40, False)])["bracket_ps"], [16, 44])
        for settings, status in (
            ([(20, False), (40, False)], "left_censored"),
            ([(20, True), (40, True)], "right_censored"),
            ([(20, False), (40, True)], "nonmonotone"),
            ([(20, False), (20, True)], "mixed_repeats"),
            ([(20, True), (21, False)], "overlapping_periods"),
            ([(20, None)], "no_selected_path"),
        ):
            result = classify(settings)
            self.assertEqual(result["status"], status)
            if "censored" not in status:
                self.assertIsNone(result["bracket_ps"])

    def test_sign_and_regret(self):
        lanes = {"A": {"bracket_ps": [40, 45]}, "B": {"bracket_ps": [50, 60]}}
        wrong = analysis.ordering(["A", "B"], lanes, 1)
        self.assertEqual(wrong["penalty_ps"], [5, 20])
        self.assertEqual(wrong["decision"], "reversal")
        self.assertEqual(
            analysis.ordering(["B", "A"], lanes, -1)["penalty_ps"], [5, 20]
        )
        self.assertEqual(analysis.ordering(["B", "A"], lanes, 1)["penalty_ps"], [0, 0])
        self.assertEqual(
            analysis.ordering(["B", "A"], lanes, 0)["decision"], "no_choice"
        )
        lanes["B"]["bracket_ps"] = [42, 60]
        self.assertEqual(
            analysis.ordering(["A", "B"], lanes, -1)["decision"], "unresolved"
        )
        lanes["B"]["bracket_ps"] = [52, None]
        self.assertEqual(
            analysis.ordering(["A", "B"], lanes, 1)["penalty_ps"], [7, None]
        )
        lanes["B"]["bracket_ps"] = None
        self.assertIsNone(analysis.ordering(["A", "B"], lanes, 1)["penalty_ps"])


class Retention(unittest.TestCase):
    def test_failed_capture(self):
        config = fixture.settings()
        plan = p.plan(config)

        class Extra(fixture.Fixture):
            def record(self, i, action):
                data, env = super().record(i, action)
                if i == 1:
                    data = data.replace(b",0,1,1,00,00,0,", b",1000,1,1,00,00,0,", 1)
                return data, env

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "pre.json"
            raw = root / "untrusted"
            p.write(path, p.canonical(plan))
            tag = digest(path.read_bytes())
            adapter = Extra(plan)
            with self.assertRaisesRegex(ValueError, "clock or payload"):
                collect.collect(path, tag, raw, adapter)
            self.assertTrue(adapter.isolated())
            self.assertEqual(
                json.loads((raw / "incomplete.json").read_bytes())["index"], 1
            )
            self.assertTrue((raw / "000001.csv.gz").exists())
            self.assertFalse((raw / "complete.json").exists())
            self.assertFalse((raw / "000002.csv.gz").exists())
            with self.assertRaises(FileExistsError):
                collect.collect(path, tag, raw, adapter)
            with self.assertRaises(ValueError):
                collect.replay(path, tag, raw, "0" * 64)

    def test_fixture(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "safe"
            stamp, receipt = fixture.run(root, fixture.settings())
            pre, raw = root / "plan.json", root / "raw"
            plan, rows = collect.replay(pre, stamp, raw, receipt)
            result = analysis.summarize(plan, rows)
            self.assertEqual(result["source"], p.SIM)
            self.assertFalse(result["physical_claim"] or result["approved"])
            self.assertEqual(
                result["counts"],
                {
                    "targeted": {"agreement": 2, "reversal": 2},
                    "reference": {"unresolved": 1},
                },
            )
            self.assertEqual(
                result["cases"]["261"]["endpoints"]["selected"]["penalty_ps"],
                [4920.0, 21080.0],
            )
            self.assertAlmostEqual(
                result["cases"]["261"]["rail"]["addition"]["levels"][0][
                    "mean_active_minus_held_pj"
                ],
                2.015,
            )
            for damaged in (rows[1:], rows[::-1], rows + [rows[0]]):
                with self.assertRaises(ValueError):
                    analysis.summarize(plan, damaged)
            with self.assertRaises(ValueError):
                collect.replay(pre, stamp, raw, "0" * 64)
            first = raw / "000000.csv.gz"
            backup = first.read_bytes()
            first.write_bytes(gzip.compress(gzip.decompress(backup) + b"\n"))
            with self.assertRaisesRegex(ValueError, "mismatched data"):
                collect.replay(pre, stamp, raw, receipt)
            first.write_bytes(backup)
            (raw / "000001.json").rename(raw / "changed.json")
            with self.assertRaisesRegex(ValueError, "incomplete or surplus"):
                collect.replay(pre, stamp, raw, receipt)


if __name__ == "__main__":
    unittest.main()
