"""Test stopping on the exact registered threshold and both unmodified bytes."""

import unittest
from unittest.mock import patch

from . import carrier as C


class Stop(unittest.TestCase):
    def test_first_feasible_step(self):
        seed = [(420, 420, 1420, 1420)]
        gain = [(420, 420, 1420, 1425)]
        with patch.object(C, "line", return_value=(gain, ["used"])) as run:
            for d in (0, 1, -1):
                items, record = C.advance(seed, [], C.LIMIT - 1000000 + d, None)
                self.assertEqual(items, gain if d < 0 else seed)
                self.assertEqual(record["patches"], [])
                self.assertEqual(bool(record["line"]), d < 0)
            run.assert_called_once()

    def test_clearance_before_stopping(self):
        seed = [(420, 420, 1420, 1420)]
        with self.assertRaises(ValueError):
            C.advance(seed, [(1835, 420, 1840, 1420)], C.LIMIT, None)
        with self.assertRaises(ValueError):
            C.advance([(415, 420, 1420, 1420)], [], C.LIMIT, None)
