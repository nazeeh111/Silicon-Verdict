"""Check the fanout transcript, including three absent slack fields."""

import unittest

from . import fanout as F
from .audit import read


class Diagnosis(unittest.TestCase):
    def test_real(self):
        parsed = F.verify()
        self.assertEqual(len(parsed), 32)
        self.assertEqual(parsed["f6v5-contract"]["bankX21/Q"], 9)
        self.assertEqual(parsed["f6v0-csa"], {"bankX9/Q": 10})

    def test_changed(self):
        import json

        raw = json.loads(read(F.PATH))["f6v0-csa"]
        for previous, bad in [
            ("fanout", "slew"),
            ("10", "8"),
            ("-2", "-9"),
            ("10", "11"),
            ("VIOLATED", "MET"),
        ]:
            with self.subTest(old=previous), self.assertRaises(ValueError):
                F.fanout(raw.replace(previous, bad))
