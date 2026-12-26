"""Check the independent spacing certificate and the exact six source identities."""

import json
import unittest

from manufacturing.panels.tile_edge import clearance

from . import neighbors as module


class Neighbors(unittest.TestCase):
    def test_limit(self):
        w, h = module.geometry.W, module.geometry.H
        wire = [(0, 0, 1000, 1000)]
        for axis in range(4):
            sign = -1 if axis < 2 else 1
            fill = [555, 555, w - 555, h - 555]
            fill[axis] += 135 * sign
            self.assertEqual(module.bound([fill], wire), 420)
            fill[axis] += 5 * sign
            with self.assertRaisesRegex(ValueError, "margin"):
                module.bound([fill], wire)
        for bad in ([], [(-5, 0, 50, 50)], [(0, 0, 0, 55)], [(0, 0, w, h + 5)]):
            with self.assertRaises(ValueError):
                module.bound([(420, 420, 1420, 1420)], bad)

    def test_shortfall(self):
        # A left wire of a reflected tile would meet the right island.
        width = module.geometry.W
        right = {"fill": [], "wire": [(width - 100, 450, width, 650)]}
        for margin, expected in ((420, 0), (415, 1)):
            left = {"fill": [(width - 1415, 420, width - margin, 1420)], "wire": []}
            result = clearance.assess(left, right, (1, 0), (True, False))
            self.assertEqual(result["count"], expected)
            self.assertEqual(result["extra_nm"], expected * 5)

    def test_panel(self):
        def modified(path, value):
            row = json.loads(module.TARGET.read_bytes())
            parent = row
            for k in path[:-1]:
                parent = parent[k]
            parent[path[-1]] = value
            with self.assertRaises(ValueError):
                module.verify(row)

        original = json.loads(module.TARGET.read_bytes())
        module.verify(original)
        for key in ("integrated", "approved", "physical"):
            modified([key], True)
        modified(["approval_required"], False)
        modified(["neighbors", "orientations"], 1151)
        modified(["neighbors", "failures"], 1)
        modified(["outlines", "assigned"], True)
        modified(["blocks", "carryfliptile", "minimum_setback_nm"], 415)
        modified(["blocks", "carrybase", "wires"], 0)
        modified(
            ["blocks", "carryflipbase", "streams", "filler"],
            original["blocks"]["carrybase"]["streams"]["filler"],
        )


if __name__ == "__main__":
    unittest.main()
