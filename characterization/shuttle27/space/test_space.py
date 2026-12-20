"""Reject incomplete maps, wrong cell counts, nonadjacent regions and aliasing."""

import unittest
from itertools import product

from . import model as m
from . import slots


class Screen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.status, cls.grid, cls.dims = m.read()
        cls.text = (m.HERE / "map.csv").read_text()

    def test_coverage(self):
        self.assertEqual(sum(self.dims.values()), 350)
        self.assertEqual(len(self.grid), 384)
        self.assertEqual(self.dims["6x2"], 2)
        self.assertEqual(sum(x == "F" for x in self.grid.values()), 14)
        for damaged in (
            self.text.rsplit("\n", 2)[0],
            self.text + self.text.splitlines()[1],
            self.text.replace(",F", ",Q", 1),
            self.text.replace("472260", "472261", 1),
            self.text.replace(",F", ",U", 1),
        ):
            with self.assertRaises(ValueError):
                m.unpack(damaged, self.status)
        with self.assertRaises(ValueError):
            m.unpack(self.text, {**self.status, "allocated": 371})

    def test_anchors(self):
        self.assertEqual(m.anchors({(7, 0), (8, 0)}, "2x1"), {})
        self.assertEqual(m.anchors({(1, 0), (1, 1)}, "1x2"), {})
        self.assertEqual(len(m.anchors({(1, 1), (1, 2)}, "1x2")), 2)
        self.assertEqual(m.anchors({(8, 11)}, "1x1"), {})
        self.assertEqual(len(m.anchors(m.GRID - m.FIXED, "1x1")), 318)
        self.assertEqual(len(m.anchors(m.GRID - m.FIXED, "1x2")), 284)
        self.assertEqual(len(m.anchors(m.GRID - m.FIXED, "2x2")), 248)

    def test_disjoint(self):
        grid = dict.fromkeys(m.GRID, "U")
        grid[0, 1] = grid[0, 2] = grid[1, 1] = grid[1, 2] = "F"
        self.assertEqual(m.pack(grid, "2x2", 1)["fixed_footprints"], 1)
        self.assertIsNone(m.pack(grid, "2x2", 2)["example"])
        # Two adjacent size-one slots with one branch cannot supply the pair.
        self.assertIsNone(
            m.pack({**dict.fromkeys(m.GRID, "U"), (0, 1): "F", (1, 1): "F"}, "1x1", 2)[
                "example"
            ]
        )
        grid[0, 1] = "R"
        self.assertIsNone(m.pack(grid, "2x2", 1)["example"])
        grid[8, 23] = "F"
        self.assertEqual(m.pack(grid, "2x2", 1)["minimum_moves"], 1)
        allfree = dict.fromkeys(m.GRID, "F")
        self.assertFalse(m.FIXED & m.masks(allfree)[0])

    def test_flip_invariants(self):
        for x, y in product([False, True], repeat=2):
            grid = m.orient(self.grid, x, y)
            self.assertEqual(m.pack(grid, "1x1", 1)["fixed_footprints"], 14)
            self.assertEqual(m.pack(grid, "1x1", 2)["fixed_footprints"], 48)
            for shape, n in product(("1x2", "2x2"), (1, 2)):
                row = m.pack(grid, shape, n)
                self.assertEqual(row["fixed_footprints"], 0)
                self.assertGreater(row["conditional_footprints"], 0)
                self.assertEqual(row["minimum_moves"], int(shape[0]) * 2 * n)

    def test_controls_fix_orientation(self):
        marks = slots.controls()
        self.assertEqual(slots.resolve(marks), (False, True))
        self.assertEqual(slots.resolve(m.orient(marks, True, False)), (True, True))
        with self.assertRaisesRegex(ValueError, "ambiguous orientation"):
            slots.resolve({})
        bad = dict(marks)
        bad[7, 12] = ("rom", 3, 4)
        with self.assertRaises(ValueError):
            slots.resolve(bad)
        self.assertEqual(
            sorted(r[-1] for r in slots.candidates()),
            list(range(673, 684, 2)) + list(range(737, 752, 2)),
        )
        self.assertTrue(all(r[1] == 23 for r in slots.candidates()))

    def test_no_physical_claim(self):
        with self.assertRaises(ValueError):
            m.pack(self.grid, "2x1", 1)
        self.assertIs(self.status["approved"], False)
        self.assertIs(self.status["real_assignment"], False)
        self.assertEqual(m.cart(self.status)["2*1x2"], 1265)
        with self.assertRaises(ValueError):
            m.cart(
                {
                    **self.status,
                    "spot_checks_eur": [
                        {**self.status["spot_checks_eur"][0], "total": 1115}
                    ],
                }
            )


if __name__ == "__main__":
    unittest.main()
