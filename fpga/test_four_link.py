"""Exercise the real terminal stack without a path to any hardware."""

import json
import os
import unittest
from copy import deepcopy

import four_link as run


class Link(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = {
            key: json.loads((run.STORE / f"{key}.json").read_bytes())
            for key in run.builds.MODES
        }

    def test_exact_archives(self):
        for mode, item in self.data.items():
            self.assertEqual(run.validate(mode, item), run.LOCKS[mode])
            self.assertEqual(len(item["frames"]), 68)
            self.assertFalse(item["physical"])
            with self.assertRaises(ValueError):
                run.serial.check(
                    item["frames"], mode, run.builds.LINUX, run.serial.LABEL
                )

    def test_wrong_result_and_incomplete_run(self):
        value = deepcopy(self.data["four"])
        value["frames"][-1][1] = value["frames"][-2][1]
        with self.assertRaises(ValueError):
            run.validate("four", value)
        value["frames"].pop()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            run.validate("four", value)

    def test_break_closed_loop(self):
        value = deepcopy(self.data["four"])
        # A legal packet with a correct CRC and a correct reply still needs
        # to have been issued in response to its immediate predecessor.
        tx = run.fw.packet("four", 52, 7, 255, 2, 8)
        value["frames"][52] = [tx.hex(), run.fw.reply("four", tx).hex()]
        with self.assertRaisesRegex(ValueError, "stimulus"):
            run.validate("four", value)

    def test_provenance(self):
        for k, sub in (
            ("physical", True),
            ("timing_measurement", True),
            ("hardware_authenticated", True),
            ("evidence", run.serial.LABEL),
            ("layout", "four"),
        ):
            with self.subTest(k=k), self.assertRaises(ValueError):
                run.validate("exchange4", {**self.data["exchange4"], k: sub})

    def test_full_byte_range_and_queues(self):
        x = bytes(range(256))
        with run.simulated_port() as (fd, master):
            for a, b in ((fd, master), (master, fd)):
                self.assertEqual(os.write(a, x), 256)
                self.assertEqual(run.read_block(b, 256, 15), x)
            with self.assertRaises(TimeoutError):
                run.read_block(fd, 1, 0.002)


if __name__ == "__main__":
    unittest.main()
