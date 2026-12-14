"""The published preflight records must bind the actual tests and all proof parts."""

import gzip
import json
import unittest
from copy import deepcopy

from . import preflight


class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = json.loads(gzip.decompress(preflight.BUNDLE.read_bytes()))

    def test_complete(self):
        self.assertEqual(preflight.replay()["source"]["reads"], 4196352)

    def test_faults(self):
        for k, before, after in (
            ("exercise-gates/bad_mask.rpt", "address c", "address 0"),
            ("exercise-rtl/reference.rpt", "4196352", "4196351"),
            ("src/project.v", "q14", "q13"),
            (
                "certificates/lane3.log",
                "no model found: SUCCESS!",
                "model found: FAIL!",
            ),
            ("certificates/controller.ys", "-verify", "-falsify"),
            (
                "certificates/corrupt_clock.log",
                "model found: FAIL!",
                "no model found: SUCCESS!",
            ),
            ("certificates/miter.v", "next_state", "previous_state"),
            ("proof.json", "32096.", "31000."),
        ):
            with self.subTest(file=k):
                sample = deepcopy(self.raw)
                self.assertIn(before, sample[k])
                sample[k] = sample[k].replace(before, after)
                with self.assertRaises(ValueError):
                    preflight.validate(sample)
