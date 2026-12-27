"""Independent negative controls for the three simulated output streams."""

import json
import unittest
from copy import deepcopy

from . import check_event as check


class EventArchive(unittest.TestCase):
    def test_declared_scope(self):
        truth = json.loads(check.EVENTS.read_bytes())
        self.assertEqual(len(check.source(truth)), 8)
        for field, value in (
            ("physical", True),
            ("approved", True),
            ("row", 5),
            ("commands", 5),
        ):
            doc = deepcopy(truth)
            doc["records"][0][field] = value
            with self.assertRaises(ValueError):
                check.source(doc)
        wrong = deepcopy(truth)
        wrong["records"][-1] = wrong["records"][0]
        with self.assertRaises(ValueError):
            check.source(wrong)

    def test_replacement(self):
        _, reply = check.event(0xE8E8E8BC, 0xE8E8E8A3, 1, 0, 1)
        self.assertEqual(reply[:8], bytes.fromhex("a3e8e8e8") * 2)
        self.assertEqual(reply[54:62], bytes.fromhex("5fd1d1d1") * 2)
        forced = check.override(reply, 4, 34)
        self.assertEqual(forced[:8], bytes.fromhex("4fd1d1d15bd1d1d1"))
        self.assertEqual(forced[54:], reply[54:])
        with self.assertRaisesRegex(ValueError, "hidden"):
            check.override(reply, 0, 34)
        with self.assertRaisesRegex(ValueError, "lane"):
            check.override(reply, 4, 2)

    def test_first_match(self):
        # Both corners repeat the same eligible pair. The first sample
        # exposes only one bit and cannot meet the joint criterion.
        first = check.event(1, 0, 0, 0, 1)[1]
        second = check.event(0, 1, 0, 0, 1)[1]
        choices = {
            (key, 0, 0, b): [0, 1] if not b else []
            for key in check.reader.ORDER
            for b in (0, 1)
        }
        actual = check.joint([first, second], choices, [(0, 0, 0, 1)] * 2)
        self.assertEqual(list(actual), [1])
        self.assertEqual(actual[1][0, 33], 8)


if __name__ == "__main__":
    unittest.main()
