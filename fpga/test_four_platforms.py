"""Exercise declared and simulated four-way records without programming a board."""

import unittest
from copy import deepcopy

import four_platforms as check


class Hosts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = check.audit()["layouts"]

    def test_consistency(self):
        for mode, entry in self.results.items():
            self.assertTrue(entry["uart_matches"])
            for host in check.HOSTS:
                trial = check.serial.demo(mode, host)
                self.assertEqual(trial["image"], entry["images"][host]["image"])
                self.assertEqual(trial["validated_replies"], 52)
                self.assertFalse(trial["hardware_authenticated"])
                self.assertFalse(trial["timing_measurement"])

    def test_drift(self):
        images = self.results["four"]["images"]
        for name in (
            "tx_rx_sha256",
            "inputs",
            "invalid_tx_sha256",
            "commands",
            "malformed",
        ):
            candidate = deepcopy(images[check.DARWIN])
            candidate[name] = None
            with self.assertRaises(ValueError):
                check.pair(images[check.LINUX], candidate)

    def test_negative_identity(self):
        serial = check.serial
        for mode in check.MODES:
            key = serial.image(mode, check.DARWIN)
            rows = [
                serial.line(mode, check.DARWIN, "simulated", key, tx, rx, serial.DEMO)
                for tx, rx in serial.transcript(mode, check.DARWIN)
            ]
            with self.assertRaises(ValueError):
                serial.check(rows, mode, check.DARWIN, serial.LABEL)
            with self.assertRaises(ValueError):
                serial.check(rows, mode, check.LINUX, serial.DEMO)
            rows[3]["rx"] = rows[2]["rx"]
            with self.assertRaises(ValueError):
                serial.check(rows, mode, check.DARWIN, serial.DEMO)


if __name__ == "__main__":
    unittest.main()
