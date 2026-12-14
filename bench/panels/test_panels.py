"""Controls for the two-layout DSP and masked product capture protocol."""

import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ..model import digest, dumps, loads, sha
from . import analysis, archive, fixture, model, plan


def declaration(cfg):
    menu = plan.catalog.read(cfg["layout"])
    out = {
        "macro_gds_sha256": menu["gds"],
        "integrated_gds_sha256": "1" * 64,
        "timing_report_sha256": "2" * 64,
        "interface_sha256": "3" * 64,
        "comparisons": {
            k: {
                "winner": menu["vectors"][k]["methods"][1],
                "lower_separation_fs": 50000,
                "lower_control_fs": 50001,
            }
            for k in cfg["selected"]
        },
    }
    out["post_integration_forecast_sha256"] = digest(plan.forecast_bytes(out, cfg))
    return out


class Tests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.doc = self.root / "procedure"
        self.doc.write_bytes(b"exercise")
        self.lock = self.root / "plan"
        self.raw = self.root / "raw"

    def setup_rig(self, layout="base", energy=True):
        cfg = fixture.settings(layout, energy)
        f = plan.build(cfg, self.doc.read_bytes())
        self.lock.write_bytes(archive.line(f))
        self.f = f
        self.pin = sha(self.lock)
        return fixture.Fixture(f)

    def collect(self, rig):
        return archive.collect(rig, self.lock, self.doc, self.pin, self.raw)

    def replay(self, pin=None):
        return archive.replay(self.lock, self.doc, self.pin, self.raw, pin)

    def test_catalog(self):
        for key, n in zip(plan.catalog.MODES, [27, 27, 548], strict=True):
            cases = plan.catalog.read(key)["vectors"]
            self.assertEqual(len(cases), n)
            for tag, v in cases.items():
                cmd = model.Recorder(key)
                scans = []
                result = model.transact(
                    cmd,
                    key,
                    v["operands"],
                    1,
                    lambda name, r, journal=scans: journal.append(
                        [name, None if name == "trace" else r]
                    ),
                )
                self.assertEqual(result["mismatch"], [])
                self.assertEqual(cmd.xy, v["operands"])
                f = {"layout": key, "profile": {"arms": {tag: v}}}
                self.assertEqual(
                    model.measure(f, ["sample", tag, 0, 1], scans), ([], [])
                )

    def test_offline(self):
        for key in plan.catalog.MODES:
            data = fixture.exercise(self.root / key, key)
            self.assertEqual(data["source"], plan.EXAMPLE)
            self.assertFalse(
                data["origin_verified"]
                or data["authorized"]
                or data["eligible_for_training"]
            )
            self.assertEqual(len(data["events"]), 68)
            a, b, c = data["summary"].values()
            self.assertEqual(
                (a["status"], b["status"], c["status"]),
                ("agrees", "reverses", "copy_disagreement"),
            )
            self.assertEqual(b["worst_copy"]["regret_ps"], [244, 956])
            self.assertEqual(c["worst_copy"]["order"], "overlap")
            for row in data["events"]:
                if row["event"][0] == "sample":
                    low, high = row["rail_minus_zero_pj"]
                    self.assertAlmostEqual(low, 0.312)
                    self.assertAlmostEqual(high, 0.512)
            self.assertTrue(any(row["target_misses"] for row in data["events"]))

    def test_no_rail(self):
        r = self.setup_rig("exchange", False)
        x = self.collect(r)
        self.assertEqual(len(x["events"]), 53)
        self.assertTrue(
            all(
                v["rail_pj"] is None and v["rail_minus_zero_pj"] is None
                for v in x["events"]
            )
        )
        self.assertEqual(dumps(self.replay(x["final_digest"])), dumps(x))
        with self.assertRaisesRegex(ValueError, "wrong published"):
            self.replay("0" * 64)
        with self.assertRaises(FileExistsError):
            self.collect(r)

    def test_identity(self):
        r = self.setup_rig()
        with self.assertRaisesRegex(ValueError, "wrong|mismatch"):
            plan.resolve(self.lock, self.doc, "9" * 64)
        self.doc.write_bytes(b"new")
        with self.assertRaisesRegex(ValueError, "different"):
            self.collect(r)
        self.assertFalse(self.raw.exists())
        for key in ("firmware", "catalog", "procedure", "source", "schema", "profile"):
            old = deepcopy(self.f)
            old[key] = "new"
            self.lock.write_bytes(archive.line(old))
            self.doc.write_bytes(b"exercise")
            with self.assertRaisesRegex(ValueError, "different"):
                plan.resolve(self.lock, self.doc, sha(self.lock))

    def test_selection(self):
        cfg = fixture.settings("mask")
        for tags in [
            [],
            [cfg["selected"][0]] * 2,
            cfg["selected"][::-1],
            ["compiler-target"],
        ]:
            with self.assertRaises(ValueError):
                plan.build(dict(cfg, selected=tags), b"x")

    def test_declaration(self):
        cfg = fixture.settings("base")
        x = declaration(cfg)
        f = plan.build(cfg, b"exercise", x)
        with self.assertRaises(ValueError):
            fixture.Fixture(f)
        self.assertFalse(f["authorizes_operation"])
        rig = self.setup_rig()
        records = self.collect(rig)
        results = analysis.summarize(f, records["events"])
        self.assertTrue(
            all(
                not row["screening_passed"]
                and row["status"] == "screened"
                and row["worst_copy"]["regret_ps"] is None
                for row in results.values()
            )
        )
        with self.assertRaisesRegex(ValueError, "disagree"):
            self.lock.write_bytes(archive.line(f))
            archive.collect(rig, self.lock, self.doc, sha(self.lock), self.root / "new")
        with self.assertRaisesRegex(ValueError, "integration evidence"):
            plan.build(dict(cfg, temperature_c=24), b"x", x)
        x["comparisons"][cfg["selected"][0]]["lower_separation_fs"] += 1
        with self.assertRaisesRegex(ValueError, "integration evidence"):
            plan.build(cfg, b"x", x)
        x["post_integration_forecast_sha256"] = digest(plan.forecast_bytes(x, cfg))
        f = plan.build(cfg, b"exercise", x)
        results = analysis.summarize(f, records["events"])
        self.assertEqual(results[cfg["selected"][0]]["status"], "reverses")
        x["comparisons"].pop(cfg["selected"][0])
        x["post_integration_forecast_sha256"] = digest(plan.forecast_bytes(x, cfg))
        with self.assertRaisesRegex(ValueError, "coverage"):
            plan.build(cfg, b"x", x)

    def test_journal(self):
        got = self.collect(self.setup_rig("mask"))
        with self.assertRaisesRegex(ValueError, "archive inventory"):
            (self.raw / "extra").touch()
            self.replay()
        (self.raw / "extra").unlink()
        stream = self.raw / "events.jsonl"
        original = stream.read_bytes()
        lines = original.splitlines(keepends=True)
        for altered in [
            lines[:-1],
            lines + [lines[-1]],
            lines[:3] + lines[4:],
            [lines[0].replace(b"offline_fixture", b"operator_declaration"), *lines[1:]],
        ]:
            stream.write_bytes(b"".join(altered))
            with self.assertRaises(ValueError):
                self.replay()
        stream.write_bytes(original)
        self.assertEqual(self.replay(), got)
        p = archive.tracefile(self.raw, 0)
        p.write_bytes(p.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "waveform"):
            self.replay()
        p.unlink()
        p.symlink_to(archive.tracefile(self.raw, 1).name)
        with self.assertRaisesRegex(ValueError, "non-regular"):
            self.replay()

    def test_untrusted_readback(self):
        rig = self.setup_rig()
        with (
            patch.object(rig, "errors", return_value={15: 1}),
            self.assertRaisesRegex(ValueError, "control"),
        ):
            self.collect(rig)
        self.assertTrue(rig.idle)
        self.assertTrue(archive.tracefile(self.raw, 1).exists())
        self.assertIn(b'"scan":"again"', (self.raw / "events.jsonl").read_bytes())
        with self.assertRaises(ValueError):
            self.replay()

    def test_abort_preserves_bad_preflight(self):
        rig = self.setup_rig("mask")
        with (
            patch.object(model.Recorder, "read", return_value=0),
            self.assertRaisesRegex(RuntimeError, "bad stopped"),
        ):
            self.collect(rig)
        self.assertTrue(rig.idle)
        self.assertFalse(archive.tracefile(self.raw, 1).exists())
        lines = (self.raw / "events.jsonl").read_bytes().splitlines()
        self.assertEqual(loads(lines[-1])["values"], [0] * 16)
        self.assertFalse(any(b'"complete"' in row for row in lines))
        with self.assertRaises(ValueError):
            self.replay()

    def test_pulses(self):
        rig = self.setup_rig()
        with (
            patch.object(
                rig,
                "trace",
                side_effect=lambda event: fixture.waveform(event[-1], True, third=True),
            ),
            self.assertRaisesRegex(ValueError, "two clock pulses"),
        ):
            self.collect(rig)
        self.assertTrue(rig.idle)

    def test_environment(self):
        rig = self.setup_rig()
        values = rig.environment()
        with (
            patch.object(
                rig, "environment", side_effect=[values, values, (1012, 25, values[-1])]
            ),
            self.assertRaisesRegex(ValueError, "drift"),
        ):
            self.collect(rig)
        self.assertFalse(archive.tracefile(self.raw, 1).exists())
        with self.assertRaisesRegex(ValueError, "time"):
            archive.environment(
                list(values), self.f, archive.utc("2026-12-15T00:00:00Z")
            )
        with self.assertRaisesRegex(ValueError, "time"):
            archive.environment([1000, 25, "2100-01-01T00:00:00Z"], self.f, None)

    def test_excessive_margins_and_unresolved(self):
        groups = [[(10, 12, [])], [(14, 16, [1])]]
        self.assertEqual(archive.protocol.bracket(groups, 1)[0], "nonmonotonic")
        groups[0].append((10, 12, [1]))
        groups[1] = [(14, 16, [])]
        self.assertEqual(archive.protocol.bracket(groups, 1)[0], "mixed_repeats")
        groups[1] = [(12, 15, [])]
        self.assertEqual(archive.protocol.bracket(groups, 1)[0], "overlapping_levels")
        bounds = {str(i): ["left_censored", None, 1200] for i in range(4)}
        self.assertEqual(
            analysis.worst_copy(bounds, list(range(4)), 1)["order"], "unresolved"
        )

    def test_inconsistent_reads(self):
        rig = self.setup_rig("mask")
        self.assertTrue(rig.idle)
        scan = []
        tag = self.f["selected"][0]
        v = self.f["profile"]["arms"][tag]
        model.transact(
            model.Recorder("mask"),
            "mask",
            v["operands"],
            1,
            lambda name, r: scan.append([name, None if name == "trace" else r]),
        )
        scan[-1][1][1] ^= 1
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            model.measure(self.f, ["sample", tag, 0, 1], scan)
        scan[-2][1][1] ^= 1
        self.assertEqual(model.measure(self.f, ["sample", tag, 0, 1], scan), ([1], []))
        with self.assertRaisesRegex(ValueError, "guard"):
            model.measure(self.f, ["guard", tag, 0, 1], scan)
