"""Test partial and complete depletion using physical addresses."""

import unittest
from copy import deepcopy

from . import menu, menu_check


class Survivor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = menu.checked()
        cls.cells = menu_check.verify(cls.doc)

    def test_last(self):
        for n, panel in enumerate(self.doc["disjoint"]):
            lost = [max(row) for k, row in enumerate(self.cells) if k != n]
            result = menu.select(self.doc, lost)
            self.assertEqual((result["remaining"], result["chosen"]), (1, panel))
            self.assertFalse(result["assigned"])
        lost = [min(p) for p in self.cells]
        self.assertIsNone(menu.select(self.doc, lost)["chosen"])
        self.assertEqual(
            menu.select(self.doc, [], True)["chosen"], self.doc["preferred"]
        )

    def test_nonanchor(self):
        row = self.doc["disjoint"][0]
        cell = min(self.cells[0] - set(row))
        pick = menu.select(self.doc, [cell])
        self.assertEqual(pick["remaining"], 9)
        self.assertNotEqual(pick["chosen"], row)
        for bad in ([481], [cell, cell], [None]):
            with self.assertRaisesRegex(ValueError, "withdrawal"):
                menu.select(self.doc, bad)

    def test_overlap(self):
        changed = deepcopy(self.doc)
        changed["disjoint"][4] = changed["disjoint"][1]
        with self.assertRaisesRegex(ValueError, "collision"):
            menu_check.verify(changed)
