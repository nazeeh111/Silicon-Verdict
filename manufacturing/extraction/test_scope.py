"""Counterexamples for scope, missing islands and positive-control substitution."""

import unittest
from copy import deepcopy

from manufacturing.records import digest, formatted

from .audit import FIXTURES, fixtures, saved
from .macro import controls
from .probe import LAYERS, box


class Extraction(unittest.TestCase):
    def test_fixture(self):
        original = saved("probe", FIXTURES)
        self.assertEqual(fixtures(original)[10], [3, 3, 82])
        for poison in ("approval", "rows", "positive", "absence", "tool", "node"):
            bad = deepcopy(original)
            grid = bad["result"]
            if poison == "approval":
                bad["authorization"] = True
            elif poison == "rows":
                grid["10-filler"]["detailed"].pop()
            elif poison == "positive":
                grid["30-drawing"] = grid["30-filler"]
            elif poison == "absence":
                grid.pop("50-bare")
            elif poison == "tool":
                bad["tool"] = "local"
            else:
                grid["126-filler"]["ext_counts"]["node"] = 2
            with self.subTest(poison=poison), self.assertRaises(ValueError):
                fixtures(bad)

    def test_stream(self):
        rectangle = (0, 0, 3000, 3000)
        islands = b"".join(box(n, 22, *rectangle) for n in LAYERS)
        bare = b"leadend"
        layout = bare[:4] + islands + bare[4:]
        record = {
            "original": digest(bare),
            "diagnostic": digest(layout),
            "insert": {
                "position": 4,
                "length": len(islands),
                "sha256": digest(islands),
            },
            "layers": {
                n: {"count": 1, "rectangles_sha256": digest(formatted([rectangle]))}
                for n in ("M2", "M3", "M4", "TM1")
            },
        }
        self.assertEqual(
            controls(record, bare, layout)["drawing"],
            bare[:4] + b"".join(box(n, 0, *rectangle) for n in LAYERS) + bare[4:],
        )
        for i in (0, 4, 18, 19, 41, 65, len(layout) - 1):
            changed = bytearray(layout)
            changed[i] ^= 1
            attack = deepcopy(record)
            attack["diagnostic"] = digest(changed)
            attack["insert"]["sha256"] = digest(changed[4:-3])
            with self.subTest(offset=i), self.assertRaises(ValueError):
                controls(attack, bare, bytes(changed))
