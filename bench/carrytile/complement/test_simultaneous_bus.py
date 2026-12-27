"""Check the exact byte programs, selections and negative controls."""

import csv
import hashlib
import io
import json
import unittest

from . import simultaneous_bus as bus


class Replay(unittest.TestCase):
    def test_expected_bytes(self):
        inputs = bus.load()
        records = json.loads((bus.ROOT / "simultaneous_bus.json").read_bytes())
        earlier = bus.vectors.streams()
        for label in bus.LABELS:
            with self.subTest(label=label):
                info, table, example = bus.build(label, inputs, 253)
                self.assertEqual(info, records[label])
                self.assertEqual(len(example["program"]), 124)
                self.assertIs(example["physical"], False)
                rows = list(csv.DictReader(io.StringIO(table.decode("ascii"))))
                self.assertEqual(len(rows), 4752)
                self.assertEqual(
                    sum(r["sum_transaction"] == "absent" for r in rows), 216
                )
                both = [
                    r
                    for r in rows
                    if r["sum_transaction"].isdigit()
                    and r["copy_transaction"].isdigit()
                ]
                self.assertEqual(
                    len(both),
                    {"original": 2696, "six": 4440, "eight": 4536, "universal": 4536}[
                        label
                    ],
                )
                if label == "original":
                    self.assertEqual(
                        info["steps_sha256"],
                        hashlib.sha256(earlier["steps.hex"]).hexdigest(),
                    )
                    self.assertEqual(
                        info["expected_sha256"],
                        hashlib.sha256(earlier["banks.bin"]).hexdigest(),
                    )

    def test_one_trial_means_one_trial(self):
        left = bytearray(108)
        right = bytearray(108)
        left[54] = 128
        right[61] = 64
        trials = [(0, left), (1, right)]
        self.assertEqual(bus.first_hit(trials, 7, 30), "miss")
        right[54] = 128
        self.assertEqual(bus.first_hit(trials, 7, 30), 1)
        self.assertEqual(bus.first_hit(trials, None, 30), "absent")
        self.assertEqual(bus.first_hit(trials, 7, 31), "miss")
        self.assertEqual(bus.first_hit(trials, 7, 7), "miss")


if __name__ == "__main__":
    unittest.main()
