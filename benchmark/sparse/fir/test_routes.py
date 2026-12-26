"""Unit checks of the interrupted attempt ledger and explicit issue admission."""

import unittest
from copy import deepcopy

from . import routes as R


class Compare(unittest.TestCase):
    def test_no_skipped_keys(self):
        original = {
            "map": "known",
            "sides": {"left": {"nets": 23}, "right": {"nets": 14}},
        }
        repeat = deepcopy(original)
        self.assertEqual(R.differences(original, repeat), [])
        repeat["sides"]["left"]["nets"] += 1
        del repeat["sides"]["right"]
        repeat["new"] = 42
        self.assertEqual(
            R.differences(original, repeat),
            ["trial.new", "trial.sides.left.nets", "trial.sides.right"],
        )

    def test_census(self):
        self.assertEqual(set(R.F.ROUTES), set("abcdefgh"))
        self.assertEqual(set(R.partial.PINS), {"a", "b"})
        self.assertEqual(R.place.producer()["prediction"], R.place.PREDICTION)
        self.assertNotEqual(R.place.PREDICTION, R.place.FREEZE)


if __name__ == "__main__":
    unittest.main()
