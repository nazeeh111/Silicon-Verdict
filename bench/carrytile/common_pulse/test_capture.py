"""Exercise private replay with synthetic scope captures only."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest

from .. import analysis, collect, fixture, protocol
from . import exercise, replay


class Capture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = Path(__file__).resolve().parents[3] / "build" / "common-pulse"
        out.mkdir(parents=True, exist_ok=True)
        cls.temp = tempfile.TemporaryDirectory(dir=out, ignore_cleanup_errors=True)
        cls.addClassCleanup(cls.temp.cleanup)
        root = Path(cls.temp.name)
        cls.summary = exercise.exercise(root / "test")
        cls.folder = root / "test" / "carrytile-matched-3"
        seals = json.loads((cls.folder / "digests.json").read_bytes())
        cls.args = (cls.folder / "plan.json", seals["pretest"], cls.folder / "raw", seals["completion"])
        cls.plan, cls.rows = collect.replay(*cls.args)

    def test_full_replay(self):
        record = Path(__file__).with_name("synthetic.json").read_bytes()
        self.assertEqual(sha256(record).hexdigest(),
                         "39046dfecab48fa7f189dcd413d0fb0efa55d4bad18a8b9eaf6648a5ccdcc680")
        self.assertEqual(record, protocol.canonical(self.summary))
        self.assertEqual(sum(case["events"] for values in self.summary.values()
                             for case in values.values()), 688)
        for layout, values in self.summary.items():
            for value in values.values():
                self.assertEqual(value["source"], "synthetic_fixture")
                self.assertEqual(value["layout"], layout)
                self.assertFalse(value["device_verified"] or value["physical_claim"]
                                 or value["approved"] or value["eligible_for_training"])

    def test_corrupt_receipts(self):
        path, before, folder, after = self.args
        with self.assertRaisesRegex(ValueError, "pretest hash"):
            replay.assess(path, "0" * 64, folder, after)
        with self.assertRaisesRegex(ValueError, "completion digest"):
            replay.assess(path, before, folder, "0" * 64)

    def test_complete_schedule(self):
        with patch.object(collect, "replay", return_value=(self.plan, self.rows[:-1])):
            with self.assertRaisesRegex(ValueError, "schedule coverage"):
                replay.assess(*self.args)

    def test_ambiguity(self):
        # The downstream supplement cannot override the original invalidity
        # gates, even when it would find discordant paired outcomes.
        for cause in ("mixed_repeats", "nonmonotone", "no_selected_path", "overlapping_periods"):
            usual = analysis.summarize(self.plan, self.rows)
            usual["cases"]["10001"]["endpoints"]["selected"]["methods"]["default"]["status"] = cause
            with self.subTest(cause=cause), (
                patch.object(collect, "replay", return_value=(self.plan, self.rows))
            ), patch.object(analysis, "summarize", return_value=usual):
                result = replay.assess(*self.args)
                self.assertIsNone(result["cases"]["10001"]["perturbation_fs"])

    def test_read_twice(self):
        case = self.plan["predictions"]["cases"]["10001"]
        row = next(r for r in self.rows if r["event"][:3] == ["sample", 10001, "addition"])
        replay.observation(case, row, False)
        with self.assertRaisesRegex(ValueError, "method placement"):
            replay.observation(case, row, True)
        with self.assertRaisesRegex(ValueError, "selected bit disagreement"):
            other = deepcopy(row)
            other["target_failed"][0] = not other["target_failed"][0]
            replay.observation(case, other, False)
        for positions, message in [((54,), "scans"), ((54, 107), "altered lane outcome")]:
            alter = bytearray.fromhex(row["raw"])
            for pos in positions:
                alter[pos] ^= 1
            with self.assertRaisesRegex(ValueError, message):
                replay.observation(case, {**row, "raw": alter.hex()}, False)
