"""Preserve the distinction between SPICE equality and tracked EXT disagreement."""

import json
import unittest
from copy import deepcopy

from . import pairs


class Repeated(unittest.TestCase):
    def test_census(self):
        results = pairs.verify()
        self.assertEqual(len(results), 9)
        self.assertEqual(results["toggle_area_bare"], [0, 16, 845011, 16, 24, 24])
        self.assertEqual(sum(row[-1] for row in results.values()), 1292)

    def test_inconsistency(self):
        doc = json.loads((pairs.DIR / "repeat.json").read_bytes())
        first = json.loads((pairs.DIR / "macro.json").read_bytes())
        for key in (
            "count",
            "direction",
            "identity",
            "sign",
            "endpoint",
            "device",
            "lost",
        ):
            with self.subTest(field=key):
                raw = deepcopy(doc)
                row = raw["runs"]["sv1"]["bare"]
                if key == "count":
                    row["delta"]["caps"][1] += 1
                elif key == "direction":
                    row["first"], row["second"] = row["second"], row["first"]
                elif key == "identity":
                    row["second"]["extraction_sha256"] = row["first"][
                        "extraction_sha256"
                    ]
                elif key == "sign":
                    row["delta"]["signs"][0].pop("positive")
                elif key == "endpoint":
                    row["delta"]["changed_sums"] = 999
                elif key == "device":
                    raw["physical"] = True
                else:
                    raw["runs"].pop("sv1")
                with self.assertRaises(ValueError):
                    pairs.panel(first, raw)

    def test_different_export(self):
        doc = json.loads((pairs.DIR / "repeat.json").read_bytes())
        first = json.loads((pairs.DIR / "macro.json").read_bytes())
        first["result"]["toggle_area"]["drawing"]["spice_cap_sha256"] = "a" * 64
        with self.assertRaisesRegex(ValueError, "SPICE"):
            pairs.panel(first, doc)


if __name__ == "__main__":
    unittest.main()
