"""Changes that must falsify the loss and assignment certificates."""

import json
import unittest
from copy import deepcopy

from . import place, verify


class HeldBranches(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = json.loads(place.OUTPUT.read_bytes())
        cls.free = place.free_grid()

    def test_replacement(self):
        self.assertEqual(verify.audit(self.record)[0], 4276800)
        self.assertEqual(place.result(), self.record)
        for key in ("previous_branches", "maximin"):
            branches = self.record[key]["left"]
            losses = self.record["proofs"][str(branches[-1])]["remove"]
            denied = place.replace(self.free, branches, losses)
            self.assertEqual(denied["choices"], 0)
            self.assertIsNone(denied["addresses"])
            for k in losses:
                got = place.replace(self.free, branches, [v for v in losses if v != k])
                self.assertTrue(got["choices"])
                self.assertEqual([a // 32 for a in got["addresses"][::2]], branches)
                self.assertEqual(got["decision"], "HOLD")

    def test_unavailable(self):
        for bad in ([481], [420, 420], [True], [-1], [1024]):
            with self.assertRaisesRegex(ValueError, "unknown"):
                place.replace(self.free, place.CURRENT, bad)

    def test_invalid_claim(self):
        for bad in [
            {**self.record, "physical": True},
            {**self.record, "lost": [354]},
            {**self.record, "footprints": {"1x1": 178}},
        ]:
            with self.assertRaises(ValueError):
                verify.audit(bad)

    def test_fake_packing(self):
        for field in ("remove", "disjoint_pairs"):
            bad = deepcopy(self.record)
            values = bad["proofs"]["21"][field]
            values[1] = values[0]
            with self.assertRaises(ValueError):
                verify.audit(bad)

    def test_preference(self):
        changed = deepcopy(self.record)
        changed["maximin"]["selected"][4] = 801
        with self.assertRaisesRegex(ValueError, "nonoptimal assignment"):
            verify.audit(changed)
