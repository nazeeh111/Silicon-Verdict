"""Challenge the first-observation rule on an earlier, routed menu."""

import json
import unittest
import zlib
from copy import deepcopy
from pathlib import Path

from .attempts import reconcile


class Replays(unittest.TestCase):
    def setUp(self):
        archive = Path(__file__).resolve().parents[1] / "remaining/records/a.json.z"
        records = json.loads(zlib.decompress(archive.read_bytes()))["results"]
        self.jobs = sorted(records)[:10]
        self.data = {
            (k, face): side
            for k in self.jobs
            for face, side in records[k]["sides"].items()
        }
        self.key = self.jobs[0], "left"

    def test_earliest(self):
        previous = {self.key: deepcopy(self.data[self.key])}
        entries = [(41, 1, {}), (41, 2, previous), (42, 1, self.data)]
        owners = reconcile(self.jobs, entries)
        self.assertEqual(owners[self.key], (41, 2))
        self.assertEqual(owners[(self.jobs[0], "right")], (42, 1))
        self.data[self.key]["cap_af"] += 1
        with self.assertRaisesRegex(ValueError, "conflicting"):
            reconcile(self.jobs, entries)

    def test_failure_sticks(self):
        flagged = deepcopy(self.data[self.key])
        flagged["issues"].append("antenna")
        with self.assertRaisesRegex(ValueError, "conflicting"):
            reconcile(self.jobs, [(1, 1, {self.key: flagged}), (2, 1, self.data)])
        self.data[self.key] = flagged
        admitted = reconcile(
            self.jobs, [(1, 1, {self.key: flagged}), (2, 1, self.data)]
        )
        self.assertEqual(admitted[self.key], (1, 1))
        self.assertIn("antenna", self.data[self.key]["issues"])

    def test_incomplete(self):
        for sequence, reason in (
            ([(12, 1, None), (13, 1, self.data)], "unrecoverable"),
            ([(15, 1, {}), (14, 1, self.data)], "order"),
            ([(16, 1, {}), (16, 1, self.data)], "duplicate"),
            ([(17, 1, {self.key: self.data[self.key]})], "incomplete"),
        ):
            with self.subTest(reason), self.assertRaisesRegex(ValueError, reason):
                reconcile(self.jobs, sequence)


if __name__ == "__main__":
    unittest.main()
