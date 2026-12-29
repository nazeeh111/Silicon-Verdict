"""Check the independent reader, including corrupt cases with updated metadata."""

import copy
import json
import unittest

from . import pack, replay


class Kit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = pack.payload()
        cls.scores = json.loads(cls.files["results.json"])
        cls.positions = json.loads(cls.files["positions.json"])
        cls.table = replay.timing(cls.files["timing.u32le"])

    def test_exact_inventory(self):
        self.assertEqual(len(self.files), 40)
        pack.verify(pack.DEST.read_bytes(), self.files)
        expected = pack.build(self.files)
        self.assertEqual(expected, pack.build(self.files))
        pack.verify(expected, self.files)
        for wrong in (
            {**self.files, "another": b""},
            {**self.files, "replay.py": b"different"},
        ):
            with self.assertRaises(ValueError):
                pack.verify(pack.build(wrong), self.files)

    def test_false_witness(self):
        altered = copy.deepcopy(self.scores)
        target = altered["panels"]["0/ff/encode"]["witnesses"]["common"]["case"]
        target["orders"][1]["targets"][0] ^= 1
        with self.assertRaisesRegex(ValueError, "witness order"):
            replay.outcomes(altered, self.positions, self.table)

    def test_wrong_population(self):
        changed = copy.deepcopy(self.scores)
        changed["panels"]["0/ff/encode"]["counts"]["strict_visible"] += 1
        with self.assertRaisesRegex(ValueError, "eligibility"):
            replay.outcomes(changed, self.positions, self.table)

    def test_wrong_clock_and_missing_bit(self):
        for key in ("clock", "index"):
            edited = copy.deepcopy(self.positions)
            row = edited["observed"]["0/ff/encode"]["0"]["common"]
            if key == "clock":
                row["requests_ps"][0] -= 1
            else:
                row["by_minimum"] = {"0": row["whole_count"]}
            with self.assertRaisesRegex(ValueError, "restricted choice"):
                replay.outcomes(self.scores, edited, self.table)

    def test_stream_boundaries(self):
        raw = self.files["demo/carrytile-f8/rtl.bin.z"]
        for changed in (raw[:-1], raw + raw, raw + b"\0"):
            with self.assertRaises(ValueError):
                replay.unpack(changed, 56 * 108)
        with self.assertRaises(ValueError):
            replay.timing(self.files["timing.u32le"][:-1])
