"""Test the standalone reader on earlier routes and deliberate faults."""

import csv
import json
import unittest
from copy import deepcopy
from pathlib import Path

try:
    from . import independent as audit
except ImportError:
    import independent as audit


class Recount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1] / "gain" / "records"
        cls.routes = {
            k: audit.read(root / (k + ".json"))["panel"] for k in ("left", "right")
        }
        with (root / "costs.csv").open(newline="") as source:
            cls.published = {
                (x["task"], x["method"]): x for x in csv.DictReader(source)
            }

    def test_same_measure(self):
        self.assertEqual(len(self.published), 288)
        for key, sample in self.routes.items():
            obtained = {}
            for row in sample:
                pair = (row["task"], row["method"])
                observed = audit.qualified(row[key])
                self.assertEqual(observed, int(self.published[pair][key]))
                obtained[pair] = observed
            self.assertEqual(obtained.keys(), self.published.keys())

    def test_bad_corner(self):
        clean = self.routes["left"][0]["left"]
        for key in ("ff", "tt", "ss"):
            for field, wrong in (
                ("signal_annotation", False),
                ("missing_checks", True),
                ("limit_violations", 1),
            ):
                altered = deepcopy(clean)
                altered["views"][key][field] = wrong
                self.assertIsNone(audit.qualified(altered))
            for field in ("period_fs", "hold_fs"):
                altered = deepcopy(clean)
                altered["views"][key][field] += 1
                with self.assertRaises(ValueError):
                    audit.qualified(altered)
        changed = deepcopy(clean)
        changed["connectivity"]["disconnected"] = 1
        self.assertIsNone(audit.qualified(changed))
        self.assertIsNone(
            audit.qualified({"missing": True, "reason": "retained timeout"})
        )
        with self.assertRaises(ValueError):
            audit.qualified({"missing": True, "reason": ""})

    def test_preparation(self):
        rows, decisions = audit.prepare()
        self.assertEqual(len(rows), 88)
        self.assertEqual(sum(len(v) for v in decisions.values()), 704)
        self.assertEqual(
            audit.coefficients({"ops": [["<<", 1, 7], ["-", 2, 0]]}), (255, 128)
        )
        for broken in ([["+", 0, 2]], [["+", -1, 0]], [["<<", 0, 8]], [["X", 1, 0]]):
            with self.assertRaises(ValueError):
                audit.coefficients({"ops": broken})
        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=audit.unique)


if __name__ == "__main__":
    unittest.main()
