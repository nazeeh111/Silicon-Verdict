"""Adverse controls for the independent area certificate."""

import unittest

from . import dual


class Axis(unittest.TestCase):
    def test_single(self):
        old = (420, 420, 1420, 1420)
        full = (420, 420, 5420, 1420)
        self.assertEqual(dual.certify("x", [old], [full], [])["bound_nm2"], 5000000)
        self.assertEqual(dual.certify("x", [full], [full], [])["flow_nm"], 1000)
        with self.assertRaisesRegex(ValueError, "uncertified"):
            dual.certify("x", [old], [old], [])
        with self.assertRaisesRegex(ValueError, "orthogonal"):
            dual.certify("y", [old], [full], [])
        with self.assertRaisesRegex(ValueError, "shape limits"):
            dual.certify("x", [old], [(415, 420, 1415, 1420)], [])
        with self.assertRaisesRegex(ValueError, "tie"):
            dual.certify("x", [full], [(425, 420, 5425, 1420)], [])

    def test_collisions_and_order(self):
        old = [(420, 420, 1420, 1420), (1840, 420, 2840, 1420)]
        with self.assertRaisesRegex(ValueError, "changed fill order"):
            dual.certify("x", old, list(reversed(old)), [])
        with self.assertRaisesRegex(ValueError, "changed wire order"):
            dual.certify("x", old[:1], [(3260, 420, 8260, 1420)], old[1:])
        with self.assertRaisesRegex(ValueError, "fill separation"):
            dual.certify("x", old, [old[0], (1835, 1420, 2835, 2420)], [])

    def test_diagonal(self):
        fixed = [(3000, 1670, 3200, 1750)]
        # Vertical separation 250. The horizontal distance 340 is
        # sufficient but a 335 nm gap collides on the same grid.
        initial = [(420, 420, 1420, 1420)]
        r = dual.certify("x", initial, [(420, 420, 2660, 1420)], fixed)
        self.assertEqual(r["bound_nm2"], 2240000)
        with self.assertRaisesRegex(ValueError, "wire separation"):
            dual.certify("x", initial, [(420, 420, 2665, 1420)], fixed)

    def test_nonlocal_cut(self):
        neighbors = [(420, 420, 2420, 2420), (2840, 420, 4840, 1420)]
        wires = [(5260, 420, 5400, 2420)]
        with self.assertRaisesRegex(ValueError, "uncertified"):
            dual.certify("x", neighbors, neighbors, wires)
        best = [(420, 420, 3420, 2420), (3840, 420, 4840, 1420)]
        self.assertEqual(
            dual.certify("x", neighbors, best, wires)["bound_nm2"], 7000000
        )


if __name__ == "__main__":
    unittest.main()
