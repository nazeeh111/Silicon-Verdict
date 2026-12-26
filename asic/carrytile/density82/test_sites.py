"""Independently label individual sites and try bad final placements."""

import json
import unittest
import zlib

from . import sites as S


class Floorplan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(zlib.decompress(S.OUT.read_bytes()))

    def test_every_site(self):
        inventory = S.run()
        for label, rows in self.data["layouts"].items():
            used = set()
            for _, cell, x, y, _ in rows:
                for i in range(self.data["widths"][cell]):
                    self.assertNotIn((x + i * 480, y), used)
                    used.add((x + i * 480, y))
            self.assertEqual(
                used,
                {(2880 + x * 480, 3780 * y) for x in range(409) for y in range(1, 40)},
            )
            self.assertEqual(len(used), inventory[label]["sites"])

    def test_illegal_placements(self):
        doc = S.source(S.above, "carrybase")
        data = self.data["layouts"]["carrybase-82"]
        sizes = self.data["widths"]
        first, second = data[:2]
        for ix, value in (
            (0, second[0]),
            (1, "unknown"),
            (2, first[2] + 5),
            (2, first[2] + 480),
            (3, first[3] + 1),
            (4, "S"),
        ):
            changed = list(map(list, data))
            changed[0][ix] = value
            with self.assertRaises(ValueError):
                S.check(changed, sizes, doc)
        with self.assertRaises(ValueError):
            S.check(data[1:], sizes, doc)
