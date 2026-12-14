"""Shuttle-independent tests of the signed capacitor and polygon inventory."""

import json
import unittest
from fractions import Fraction

from scripts.archive_run import CAPS_FILES

from . import check, extract


class Extraction(unittest.TestCase):
    def test_units_and_duplicates(self):
        values = {"0a": 11, "3a": 2, "2.1F": 1, "-4.9e-4p": 3, "1.1e-15": 1, "1N": 2}
        self.assertEqual(Fraction(*extract.in_ff(values)), Fraction(2000001736, 1000))
        self.assertEqual(extract.in_ff({"1e-3F": 1000, "0p": 5}), [1, 1])
        for token in ("1x", "0.1pf", "nan", "1aZ", "--0.5", "1.e4000"):
            with self.assertRaises(ValueError):
                extract.in_ff({token: 2})

    def test_incomplete_or_unqualified_copy(self):
        root = check.DEST / "devices"
        geometry = json.loads((root / "density.json").read_bytes())
        boxes = json.loads((root / "rectangles.json").read_bytes())
        self.assertEqual(sum(map(len, boxes.values())), 5974)
        with self.assertRaises(ValueError):
            extract.construct(b"", geometry, {**boxes, "M2": []})
        geometry["diagnostic"]["rules"]["markers"] = 1
        with self.assertRaises(ValueError):
            extract.construct(b"", geometry, boxes)

    def test_no_spice_execution_or_gds_published_in_this_stage(self):
        self.assertEqual(
            CAPS_FILES,
            {"audit/" + name + ".json" for name in (*extract.NAMES, "response")},
        )
        row = extract.record()
        self.assertEqual(
            (row["approved"], row["physical"], row["decision"]), (False, False, "HOLD")
        )
