"""One observed transfer may serve several dependent comparisons."""

import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from ..model import digest, sha
from . import analysis, archive, cohort, compressed, fixture, model, plan, wires
from .test_panels import declaration


class Compression(unittest.TestCase):
    def test_complete_commands(self):
        for mode, (measurements, total) in compressed.COUNT.items():
            f = plan.build(fixture.settings("mask", suite=mode), b"offline")
            self.assertEqual(len(f["selected"]), total)
            groups = f["profile"]["groups"]
            self.assertEqual(len(groups), measurements)
            self.assertEqual(len(list(plan.sequence(f))), 17 * measurements + 17)
            checked = set()
            operands = set()
            for k, tags in groups.items():
                self.assertEqual(tags, sorted(set(tags)))
                self.assertEqual(k, tags[0])
                self.assertFalse(checked.intersection(tags))
                checked.update(tags)
                values = f["profile"]["arms"][k]["operands"]
                self.assertNotIn(tuple(values), operands)
                operands.add(tuple(values))
                u, v = values
                result = model.cycle(v, model.product(u) ^ v)
                for name in tags:
                    item = f["profile"]["arms"][name]
                    src, bit = item["launch"], item["bit"]
                    self.assertEqual(values, item["operands"])
                    self.assertEqual(u ^ v, 1 << src)
                    self.assertEqual(((v ^ result) >> bit) & 1, 1)
                    if mode == "directed":
                        self.assertTrue(
                            name.endswith(f"-d{(u >> src) & 1}{(v >> bit) & 1}")
                        )
            self.assertEqual(sorted(checked), f["selected"])
            facts = wires.vectors("mask", mode)[2]
            self.assertEqual(facts["tests"], measurements)
            self.assertEqual(facts["targets"], total)
            self.assertEqual(facts["reads"], 256 * measurements)

    def batch(self):
        cmd = compressed.groups(compressed.read("position")["vectors"])
        tags = max(cmd.values(), key=len)
        cfg = fixture.settings("mask", selected=tags, suite="position")
        return cfg, plan.build(cfg, b"example")

    def test_per_bit_errors_and_guards(self):
        _, f = self.batch()
        cases = f["profile"]["arms"]
        k = f["selected"][0]
        u, v = cases[k]["operands"]
        scans = []

        def record(label, row):
            scans.append([label, None if label == "trace" else deepcopy(row)])

        model.transact(model.Recorder("mask"), "mask", [u, v], 1900, record)
        event = ["sample", k, 0, 1900]
        self.assertEqual(
            model.measure(f, event, scans), ([], {name: [] for name in cases})
        )
        for d in scans[-2:]:
            d[1][0] ^= 1
        wrong, targets = model.measure(f, event, scans)
        self.assertEqual(wrong, [0])
        self.assertEqual(
            targets,
            {
                k: [0] if r["bit"] == 0 and 0 in r["lanes"] else []
                for k, r in cases.items()
            },
        )
        self.assertGreater(sum(bool(v) for v in targets.values()), 1)
        self.assertRaisesRegex(
            ValueError, "guard", model.measure, f, ["guard", k, 0, 1900], scans
        )
        cases[f["selected"][-1]]["operands"] = [u ^ 2, v ^ 2]
        self.assertRaisesRegex(ValueError, "stimulus", model.measure, f, event, scans)
        for d in scans[-2:]:
            d[1][15] ^= 1
        self.assertRaisesRegex(ValueError, "control", model.measure, f, event, scans)

    def test_single_rail_account(self):
        cfg, f = self.batch()
        with TemporaryDirectory() as work:
            root = Path(work) / "shared"
            a = fixture.exercise(
                root, "mask", selected=cfg["selected"], suite="position"
            )
            self.assertEqual(len(a["events"]), 34)
            samples = [e for e in a["events"] if e["event"][0] == "sample"]
            self.assertEqual(len(samples), 15)
            self.assertEqual(sorted(a["summary"]), f["selected"])
            self.assertEqual(
                sum(e["rail_minus_zero_pj"] is not None for e in a["events"]), 15
            )
            self.assertTrue(
                all(sorted(s["target_misses"]) == f["selected"] for s in samples)
            )
            samples[0]["target_misses"].pop(f["selected"][-1])
            self.assertRaisesRegex(
                ValueError, "target coverage", analysis.summarize, f, a["events"]
            )
            lock = root / "plan.json"
            procedure = root / "procedure.txt"
            changed = plan.resolve(lock, procedure, sha(lock))
            changed["profile"]["groups"][f["selected"][0]].pop()
            lock.write_bytes(archive.line(changed))
            self.assertRaisesRegex(
                ValueError, "different setup", plan.resolve, lock, procedure, sha(lock)
            )

    def test_distinct_forecasts(self):
        cfg, f = self.batch()
        refs = dict(cfg, selected=[k.removesuffix("-cover") for k in cfg["selected"]])
        refs.pop("suite")
        report = declaration(refs)
        report["comparisons"] = {
            k + "-cover": row for k, row in report["comparisons"].items()
        }
        self.assertRaisesRegex(
            ValueError, "integration evidence", plan.build, cfg, b"example", report
        )
        report["post_integration_forecast_sha256"] = digest(
            plan.forecast_bytes(report, cfg)
        )
        live = plan.build(cfg, b"example", report)
        self.assertTrue(all(not analysis.forecast(live, k)[1] for k in f["selected"]))
        self.assertRaisesRegex(ValueError, "refusing", fixture.Fixture, live)
        report["comparisons"].pop(f["selected"][-1])
        report["post_integration_forecast_sha256"] = digest(
            plan.forecast_bytes(report, cfg)
        )
        self.assertRaisesRegex(
            ValueError, "forecast coverage", plan.build, cfg, b"example", report
        )
        for mode in [None, "unknown", ""]:
            self.assertRaisesRegex(
                ValueError,
                "unknown suite",
                plan.build,
                dict(cfg, suite=mode),
                b"example",
            )
        self.assertRaisesRegex(
            ValueError,
            "multiplier",
            plan.build,
            dict(cfg, layout="exchange"),
            b"example",
        )

    def test_preserved_identity(self):
        cfg = fixture.settings("mask")
        a = plan.build(cfg, b"example")
        b = plan.build(
            dict(cfg, suite="deduplicated", run_id="another", device_id="other"),
            b"example",
        )
        self.assertEqual(a["selected"], b["selected"])
        self.assertEqual(a["catalog"], b["catalog"])
        self.assertRaisesRegex(
            ValueError, "incompatible", cohort.design, {r["run_id"]: r for r in (a, b)}
        )
