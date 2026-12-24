"""Controls on payload checking, pulse counts and the common archive reader."""

import json
import tempfile
import unittest
from pathlib import Path

from .. import pin_record, pins
from . import panel as p


class MultiEdge(unittest.TestCase):
    def test_independent_healthy(self):
        for mode in p.MODES:
            sent, expected, stim = p.standard(mode)
            self.assertEqual(len(stim.splitlines()), 80)
            self.assertEqual(len(sent), 20)
            clock = (0, 0, 0)
            for j, packet in enumerate(sent):
                data = expected[296 * j : 296 * (j + 1)]
                clock, obs = p.inspect(mode, packet, data, data, clock, p.COUNTS[j % 4])
                self.assertEqual(obs["status"], "pass")
            self.assertEqual(len(expected), 5920)

    def test_control_errors(self):
        sent, reference, _ = p.standard("four")
        good = reference[:296]
        for k, reason in ((4, "transport"), (293, "CRC"), (295, "CRC")):
            altered = bytearray(good)
            altered[k] ^= 1
            with self.assertRaisesRegex(ValueError, reason):
                p.inspect("four", sent[0], bytes(altered), good, (0, 0, 0), 1)
        with self.assertRaisesRegex(ValueError, "pulse"):
            p.inspect("four", sent[0], good, good, (0, 0, 0), 2)

    def test_shared_reader_prints_no_study_specific_fields(self):
        # A real receipt with its trials stored as cases isolates a former
        # reporting exception that followed successful byte verification.
        mode, engine = "four", "iverilog"
        source = pin_record.BASE / mode / engine
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            for entry in source.iterdir():
                (tmp / entry.name).write_bytes(entry.read_bytes())
            score = json.loads((tmp / "score.json").read_bytes())
            score["cases"] = score.pop("trials")
            changed = p.formatted(score)
            (tmp / "score.json").write_bytes(changed)
            record = json.loads((tmp / "record.json").read_bytes())
            record["score"] = p.sha(changed)
            (tmp / "record.json").write_bytes(p.formatted(record))

            def analyze(mode, rows, wire):
                result = pins.grade(mode, rows, wire)
                result["cases"] = result.pop("trials")
                return result

            actual = pin_record.read_panel(
                mode,
                engine,
                tmp,
                pins.panels(mode),
                pins.instrument(mode),
                p.model.LOGIC[mode],
                pins.PANEL,
                pins.FREEZE,
                analyze=analyze,
            )
            self.assertEqual(actual, score)
            (tmp / "wire.bin").write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "reconstructed process"):
                pin_record.read_panel(
                    mode,
                    engine,
                    tmp,
                    pins.panels(mode),
                    pins.instrument(mode),
                    p.model.LOGIC[mode],
                    pins.PANEL,
                    pins.FREEZE,
                    analyze=analyze,
                )
