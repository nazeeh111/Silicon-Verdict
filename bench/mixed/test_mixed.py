"""Exercise both assignments, instrument failures, margin veto and archive corruption."""

import json
import tempfile
import unittest
from pathlib import Path

from ..feedback.acquire import waveform
from ..model import digest, dumps, sha
from ..recording import line, tracefile
from . import analysis, catalog, fixture, model, plan, reader


class Experiments(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.dest = Path(work.name) / "session"

    def test_inventory_and_all_masks(self):
        for layout in catalog.LAYOUTS:
            arms = catalog.read(layout)["vectors"]
            self.assertEqual(len(arms), 306)
            for family in catalog.FAMILIES:
                arm = arms[family + "-target"]
                for mask in range(16):
                    actions = model.exercise(layout, arm, mask)
                    self.assertEqual(sum(x[0] == 2 for x in actions), 256)
                    self.assertEqual(sum(x[0] == 1 for x in actions), 38)
                    self.assertEqual(sum(x[0] == 3 for x in actions), 1)
                    self.assertEqual((actions[0][0], actions[-1][0]), (0, 4))
            for arm in arms.values():
                for lane in arm["lanes"]:
                    j = arm["lanes"].index(lane) // 2
                    self.assertEqual(
                        catalog.METHODS[model.role(layout, lane)], arm["methods"][j]
                    )
                    for k in (0, 1, 2):
                        out = model.expected(layout, arm, 15, k)
                        self.assertEqual(
                            sum(
                                out[b] << (8 * i)
                                for i, b in enumerate(model.offsets(lane))
                            ),
                            arm["states"][k],
                        )

    def test_separation(self):
        cfg = fixture.settings("mixed", "product")
        self.assertEqual(3, len(plan.profile(cfg)["arms"]))
        for selected in (
            [],
            ["unknown"],
            ["product-target"] * 2,
            ["filter-target", "product-target"],
        ):
            with self.assertRaises(ValueError):
                plan.profile(dict(cfg, selected=selected))
        self.assertEqual(
            len(fixture.settings("mixed", "product", True, True)["selected"]), 137
        )
        self.assertEqual(
            len(fixture.settings("mixed", "filter", True, True)["selected"]), 169
        )

    def test_record_and_replay(self):
        for layout, family, energy in (
            ("mixed", "product", True),
            ("swapped", "filter", False),
        ):
            dest = self.dest / layout
            result = fixture.exercise(dest, layout, family, energy)
            self.assertFalse(result["eligible_for_training"])
            self.assertFalse(result["authorized"])
            self.assertFalse(result["origin_verified"])
            self.assertEqual(result["source"], "offline_fixture")
            self.assertEqual(len(result["events"]), 80 if energy else 53)
            self.assertEqual(
                {s["status"] for s in result["summary"].values()},
                {"agrees", "reverses", "copy_disagreement"},
            )
            for row in result["summary"].values():
                self.assertEqual(row["samples_with_collateral"], 1)
                self.assertEqual(row["word_diagnostic"]["status"], "descriptive_only")
                watts = row["two_copies_minus_clocked_idle_pj"]
                if energy:
                    self.assertEqual(len(watts), 3)
                    for rep in watts:
                        for method, delta in zip(
                            row["methods"], (0.412, 0.618), strict=True
                        ):
                            self.assertAlmostEqual(rep[method][0], delta - 0.1)
                            self.assertAlmostEqual(rep[method][1], delta + 0.1)
                else:
                    self.assertIsNone(watts)
            args = (
                dest / "plan.json",
                dest / "procedure.txt",
                sha(dest / "plan.json"),
                dest / "raw",
                result["final_digest"],
            )
            self.assertEqual(dumps(reader.replay(*args)), dumps(result))
            f = plan.resolve(*args[:3])
            self.assertEqual(
                b"".join(map(line, reader.commands(f, args[2]))),
                (dest / "commands.jsonl").read_bytes(),
            )

    def test_truncation_and_mutations(self):
        dest = self.dest
        result = fixture.exercise(dest, "mixed", "filter", False)
        raw = dest / "raw"
        args = (
            dest / "plan.json",
            dest / "procedure.txt",
            sha(dest / "plan.json"),
            raw,
        )
        end = result["final_digest"]
        with self.assertRaisesRegex(ValueError, "digest"):
            reader.replay(*args, "f" * 64)
        for p in (tracefile(raw, 0), raw / "events.jsonl", args[1], args[0]):
            current = p.read_bytes()
            p.write_bytes(current[:-15])
            with self.assertRaises(ValueError):
                reader.replay(*args, end)
            p.write_bytes(current)
        journal = raw / "events.jsonl"
        rows = journal.read_bytes().splitlines(keepends=True)
        row = json.loads(rows[6])
        row["values"][0] ^= 1
        rows[6] = line(row)
        journal.write_bytes(b"".join(rows))
        with self.assertRaisesRegex(ValueError, "chain"):
            reader.replay(*args, end)

    def test_emergency_isolation(self):
        f, lock, procedure, pin = fixture.write_plan(
            self.dest, fixture.settings("swapped", "product", False)
        )

        class Fault(fixture.Fixture):
            def errors(self, event):
                return {15: 1}

        class ThirdEdge(fixture.Fixture):
            def trace(self, event):
                return waveform(event[-1], False, third=True)

        for rig in Fault(f), ThirdEdge(f):
            directory = self.dest / type(rig).__name__
            with self.assertRaises(ValueError):
                reader.collect(rig, lock, procedure, pin, directory)
            self.assertTrue(rig.isolated())
            self.assertTrue(tracefile(directory, 1).is_file())
            content = (directory / "events.jsonl").read_bytes()
            self.assertIn(b"capture_repeat", content)
            self.assertNotIn(b'"complete"', content)
            with self.assertRaises(ValueError):
                reader.replay(lock, procedure, pin, directory)

    def test_non_target_bit_and_disabled_register(self):
        arm = catalog.read("swapped")["vectors"]["product-target"]

        def scans(enabled):
            return [
                [
                    name,
                    None if n is None else model.expected("swapped", arm, enabled, n),
                ]
                for name, n in model.template()
            ]

        lane = arm["lanes"][0]
        for enabled in (0, 15):
            replies = scans(enabled)
            for _, data in replies[-2:]:
                data[2 * lane] ^= 1 << ((arm["bit"] + 1) % 8)
            if enabled == 0:
                with self.assertRaisesRegex(ValueError, "disabled"):
                    model.compare("swapped", arm, enabled, replies)
            else:
                outcome = model.compare("swapped", arm, enabled, replies)
                self.assertEqual(outcome["miss"], [])
                self.assertEqual(outcome["other_bit_or_function"], [lane])
                with self.assertRaisesRegex(ValueError, "control transaction"):
                    model.compare("swapped", arm, enabled, replies, True)

    def test_integration_and_screen(self):
        cfg = fixture.settings("swapped", "filter", False)
        folder = self.dest / "integration"
        folder.mkdir(parents=True)
        for k in plan.FILES:
            (folder / k).write_text("TEST ONLY " + k)
        case = plan.profile(cfg)["arms"][cfg["selected"][0]]

        def row(delta):
            corner = {
                "control_fs": 1_000_000,
                "lanes_fs": [1_200_000 + delta] * 2 + [1_200_000] * 2,
            }
            return {
                "winner": case["methods"][1],
                "corners": dict.fromkeys(("ff", "tt", "ss"), corner),
            }

        self.assertTrue(plan.screen(case, row(50001), cfg)["passed"])
        self.assertFalse(plan.screen(case, row(50000), cfg)["passed"])
        control = row(200000)
        control["corners"]["ss"]["control_fs"] = 1_160_000
        self.assertFalse(plan.screen(case, control, cfg)["passed"])
        manifest = {
            "basis": plan.binding(cfg, folder),
            "comparisons": dict.fromkeys(cfg["selected"], row(50000)),
        }
        doc = folder / "predictions.json"
        doc.write_bytes(line(manifest))
        f = plan.build(cfg, b"Test", folder)
        self.assertEqual(f["source"], plan.EXPERIMENT)
        with self.assertRaises(ValueError):
            fixture.Fixture(f)
        mock = [
            [(v - 5, v + 5, {"miss": lanes})]
            for v, lanes in (
                (1000, case["lanes"]),
                (1200, case["lanes"][:2]),
                (1400, case["lanes"][:2]),
                (1600, []),
            )
        ]
        measured = analysis.per_pair(
            mock, case, plan.screen(case, row(50000), cfg), "miss"
        )
        self.assertEqual(measured["status"], "screened")
        self.assertTrue(
            all(
                x["regret_ps"] is None
                for x in measured["copies"] + [measured["worst_copy"]]
            )
        )
        self.assertEqual(
            analysis.per_pair(mock, case, plan.screen(case, row(50001), cfg), "miss")[
                "status"
            ],
            "agrees",
        )
        path = self.dest / "lock"
        procedure = self.dest / "procedure"
        procedure.write_bytes(b"Test")
        path.write_bytes(line(f))
        args = (path, procedure, digest(line(f)))
        self.assertEqual(plan.resolve(*args), f)
        (folder / "interface.txt").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "different run"):
            plan.resolve(*args)


if __name__ == "__main__":
    unittest.main()
