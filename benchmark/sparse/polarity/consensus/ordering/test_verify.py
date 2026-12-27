"""Reject false witnesses and distinguish an open first tie from an attained tie."""

import json
import unittest
from copy import deepcopy

from . import verify


class Proof(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = json.loads((verify.HERE / "thresholds.json").read_bytes())

    def test_actual(self):
        self.assertEqual(verify.verify(self.book), (294, 0))
        a, b, c = (self.book["models"][mode]["summary"] for mode in verify.MODES)
        self.assertEqual(a["first_tie"], 20470)
        self.assertEqual(b["first_tie"], 11605)
        self.assertEqual(c["first_tie"], 11605)
        self.assertNotEqual(b["scores"], c["scores"])

    def test_same_number_at_wrong_boundary(self):
        altered = deepcopy(self.book)
        altered["models"]["separate"]["summary"]["first_tie"] = 11604
        with self.assertRaisesRegex(ValueError, "aggregate"):
            verify.verify(altered)

    def test_corrupt_endpoint(self):
        altered = deepcopy(self.book)
        tables = altered["models"]["routed"]["tasks"]
        sample = next(
            x for k in tables.values() for x in k["scores"].values() if x["offsets"]
        )
        sample["offsets"][0] = 10**20
        with self.assertRaisesRegex(ValueError, "offset"):
            verify.verify(altered)

    def test_omission(self):
        altered = deepcopy(self.book)
        altered["models"]["persistent"]["tasks"].pop("p3v0")
        with self.assertRaisesRegex(ValueError, "missing task"):
            verify.verify(altered)


if __name__ == "__main__":
    unittest.main()
