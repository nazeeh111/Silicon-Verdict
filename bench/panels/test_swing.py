"""Negative waveform controls across the actual fixture writer and replay."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ..model import sha
from ..trace import pair
from . import archive, fixture, plan


def alter(data, select, level):
    out = []
    for row in data.decode().splitlines():
        t = row.split(",")[0]
        out.append(t + "," + str(level) if t != "time_ps" and select(int(t)) else row)
    return ("\n".join(out) + "\n").encode()


def ambiguous(w):
    return w.replace(b"-20,0\n", b"-20,0\n-17,504\n-10,496\n")


class TestSwing(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sample = self.root / "scope.csv"
        self.config = fixture.settings("base", False, ["compiler-draw0"])
        self.config.update(sweep_ps=[1200, 2400], repeats=2)
        self.c = self.config["calibration"]

    def test_idle_widths_and_pulse_height(self):
        for independent in (True, False):
            asked = None if independent else 2000
            data = fixture.waveform(2000, False)
            for mutation in [
                ambiguous(data),
                alter(data, lambda t: -500 < t < 0, 490),
                alter(data, lambda t: 2400 < t < 6500, 490),
                alter(data, lambda t: 400 < t < 2000, 490),
                alter(data, lambda t: 0 < t < 400, 510),
                alter(data, lambda t: 2000 < t < 2400, 510),
                alter(data, lambda t: 0 < t < 400, 804),
                alter(data, lambda t: 120 <= t <= 160, 580),
                alter(data, lambda t: 600 <= t <= 620, 205),
            ]:
                self.sample.write_bytes(mutation)
                with self.assertRaisesRegex(ValueError, "ambiguous|runt|interrupted"):
                    pair(self.sample, self.c, asked)
            self.sample.write_bytes(data.replace(b"-20,0\n", b"-20,0\n-10,500\n"))
            observation = pair(self.sample, self.c, asked)
            self.assertEqual((observation.lower_ps, observation.upper_ps), (1972, 2028))

    def test_width_boundary(self):
        self.sample.write_bytes(fixture.waveform(2000, False))
        pair(self.sample, dict(self.c, min_high_ps=372), 2000)
        with self.assertRaisesRegex(ValueError, "runt"):
            pair(self.sample, dict(self.c, min_high_ps=373), 2000)

    def test_guard_resolution(self):
        for upper in (2401, 2459, 2460):
            with self.assertRaisesRegex(ValueError, "grid"):
                plan.build(dict(self.config, guard_ps=upper), b"check")
        plan.build(dict(self.config, guard_ps=2461), b"check")

    def test_footer_requires_full_inventory(self):
        doc = self.root / "procedure"
        doc.write_bytes(b"review")
        k = self.root / "plan.json"
        f = plan.build(self.config, doc.read_bytes())
        k.write_bytes(archive.line(f))
        raw = self.root / "raw"
        rig = fixture.Fixture(f)

        def reference(t):
            (raw / "instrument.log").touch()
            return fixture.waveform(t, False)

        with (
            patch.object(rig, "calibrate", side_effect=reference),
            self.assertRaisesRegex(ValueError, "archive inventory"),
        ):
            archive.collect(rig, k, doc, sha(k), raw)
        self.assertNotIn(b'"complete":', (raw / "events.jsonl").read_bytes())
        (raw / "instrument.log").unlink()
        with self.assertRaisesRegex(ValueError, "unfinished"):
            archive.replay(k, doc, sha(k), raw)

    def test_event_admission(self):
        doc = self.root / "procedure"
        doc.write_bytes(b"review")
        k = self.root / "plan.json"
        f = plan.build(self.config, doc.read_bytes())
        k.write_bytes(archive.line(f))
        for index, bad in enumerate(
            (
                ambiguous,
                lambda w: alter(w, lambda t: -500 < t < 0, 490),
                lambda w: alter(w, lambda t: 0 < t < 400, 510),
            )
        ):
            rig = fixture.Fixture(f)
            raw = self.root / f"exercise-{index}"

            def inject(event, mutate=bad):
                w = fixture.waveform(event[-1], False)
                return mutate(w) if event[0] == "sample" else w

            with (
                patch.object(rig, "trace", side_effect=inject),
                self.assertRaisesRegex(ValueError, "runt|ambiguous"),
            ):
                archive.collect(rig, k, doc, sha(k), raw)
            self.assertTrue(rig.idle)
            self.assertTrue(archive.tracefile(raw, 2).exists())
            self.assertNotIn(b'"complete":', (raw / "events.jsonl").read_bytes())
            with self.assertRaises(ValueError):
                archive.replay(k, doc, sha(k), raw)
