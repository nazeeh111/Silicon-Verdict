"""Replay browser exports against the separate physical coordinate solver."""

import json
import subprocess
import sys
import unittest
from copy import deepcopy

from manufacturing.records import formatted

from . import explorer as model


class Exports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sample = model.expected("three", [545])

    def test_page(self):
        self.assertEqual(model.export(), model.DISPLAY.read_bytes())

    def test_known_interior(self):
        case = model.verify_bytes(formatted(self.sample))
        self.assertEqual(case["panels"], 143320)
        self.assertNotIn(545, case["sites"])
        self.assertEqual(case["addresses"][-2:], [678, 742])

    def test_claims(self):
        for key, value in [
            ("decision", "GO"),
            ("physical", True),
            ("approved", 0),
            ("assigned", True),
            ("selected", "x"),
            ("submitted", True),
            ("certificate", "foreign"),
            ("lost", [545, 545]),
            ("lost", [545, 420]),
            ("lost", [False]),
            ("lost", ["545"]),
            ("lost", [0]),
        ]:
            with self.subTest(k=key), self.assertRaises(ValueError):
                model.verify_bytes(formatted({**self.sample, key: value}))
        with self.assertRaisesRegex(ValueError, "repeated JSON"):
            model.verify_bytes(b'{"lost":[545],"lost":[545]}')

    def test_tamper(self):
        for key in ("ready", "three", "any"):
            doc = deepcopy(self.sample)
            doc["policies"][key]["sites"][0] = 545
            with self.assertRaisesRegex(ValueError, "differs"):
                model.verify_bytes(formatted(doc))


def cross():
    raw = subprocess.check_output(
        ["node", "test/fallback.cjs", "--corpus"], timeout=3600
    )
    seen = set()
    for row in raw.splitlines():
        model.verify_bytes(row)
        seen.add(tuple(json.loads(row)["lost"]))
    all_ids = model.check.geometry()[0]
    if not all((x,) in seen for x in all_ids) or len(seen) < 275:
        raise ValueError("missing coverage")
    print(
        "Independent placement checks",
        len(seen),
        "lists,",
        6 * len(seen),
        "policy results. HOLD.",
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["--cross"]:
        cross()
    else:
        unittest.main()
