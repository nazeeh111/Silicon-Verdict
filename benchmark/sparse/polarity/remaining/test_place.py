"""Use the published ballots to test the reduced placement set."""

import unittest
from copy import deepcopy
from unittest.mock import patch

from .. import evidence
from . import place


class Layouts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.maps = place.load()

    def test_missing_case(self):
        doc = deepcopy(self.doc)
        doc["required"].pop()
        with self.assertRaisesRegex(ValueError, "union"):
            place.partition(doc)

    def test_rejected_source_swap(self):
        doc = deepcopy(self.doc)
        first = doc["required"][0]
        doc["cases"][first]["jobs"][0] = "p0v0-direct"
        with self.assertRaisesRegex(ValueError, "candidate"):
            place.partition(doc)

    def test_lock(self):
        with (
            patch.object(place, "SEAL", "0" * 64),
            self.assertRaisesRegex(ValueError, "different freeze"),
        ):
            place.load()
        with self.assertRaisesRegex(ValueError, "phase"):
            place.identity("d", {})

    def test_both_sides_of_the_panel(self):
        groups = place.partition(self.doc)
        self.assertEqual(list(map(len, groups.values())), [40, 40, 30])
        self.assertEqual(sum(map(len, groups.values())) * 2, 220)
        tasks = set()
        for key, rows in groups.items():
            stamp = place.identity(key, evidence.prior_tools(key))
            self.assertEqual(stamp["published"], place.REVISION)
            for job, (i, v, text) in rows.items():
                tasks.add(f"p{i}v{v}")
                self.assertEqual(place.sha(text.encode()), self.maps[job]["source"])
        self.assertEqual(tasks, set(self.doc["required"]))
        self.assertEqual(len(self.maps) - sum(map(len, groups.values())), 370)


if __name__ == "__main__":
    unittest.main()
