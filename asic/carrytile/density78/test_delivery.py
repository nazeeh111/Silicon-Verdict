"""Fail closed on a swapped run, stale inputs or an altered build pin."""

import unittest
from unittest.mock import patch

from .. import stage as parent
from . import delivery as D
from . import stage as S


class Checks(unittest.TestCase):
    def test_identity(self):
        self.assertEqual(set(D.PINS), set(D.KITS))
        self.assertEqual(len(set(D.KITS.values())), 2)
        for a, b in (S.MODES, S.MODES[::-1]):
            pin = D.PINS[a]
            D.validate(a, dict(pin))
            for k, v in D.PINS[b].items():
                if v != pin[k]:
                    with self.assertRaises(ValueError):
                        D.validate(a, {**pin, k: v})
            with (
                patch.object(S, "manifest", parent.manifest),
                self.assertRaises(ValueError),
            ):
                D.validate(a, pin)
            with patch.object(S, "TARGET", 76), self.assertRaises(ValueError):
                D.validate(a, pin)
