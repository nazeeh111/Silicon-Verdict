"""Verify the original controls even if two experiment folders share a mode."""

import unittest

from ..density78 import delivery as previous
from . import delivery, stage


class Evidence(unittest.TestCase):
    def test_distinct(self):
        for mode in stage.MODES:
            self.assertNotEqual(previous.KITS[mode], delivery.KITS[mode])
            with self.assertRaises(ValueError):
                delivery.validate(mode, previous.PINS[mode])
            with self.assertRaises(ValueError):
                previous.validate(mode, delivery.PINS[mode])
            pin = delivery.PINS[mode]
            for k in pin:
                with self.assertRaises(ValueError):
                    delivery.validate(mode, {**pin, k: "wrong"})
            delivery.validate(mode, pin)
