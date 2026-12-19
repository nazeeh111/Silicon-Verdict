"""Negative controls for the matched translation contract."""

import copy
import unittest

from manufacturing.density import place

from . import geometry as g


class Motion(unittest.TestCase):
    def test_motion(self):
        a = {name: [[1000, 5000, 3500, 7500]] for name in place.LEVELS}
        for d in [-5, 5]:
            z = g.move(a, d)
            self.assertEqual(z["M2"][0], [1000 + d, 5000, 3500 + d, 7500])
            self.assertEqual(z["M3"], a["M3"])
            self.assertEqual(a["M2"][0], [1000, 5000, 3500, 7500])
        self.assertRaises(ValueError, g.move, a, 0)

    def test_deformed_equal_area(self):
        # An empty stream with one valid top-level name and one ENDSTR.
        import struct

        from manufacturing.records import TOP

        name = TOP.encode()
        if len(name) % 2:
            name += b"\0"
        src = (
            struct.pack(">HH", len(name) + 4, 0x0606)
            + name
            + struct.pack(">HH", 4, 0x0700)
        )
        a = {name: [[1000, 5000, 3500, 7500]] for name in place.LEVELS}
        original = g.move(a, 5)
        data, stamp = place.insert(src, original)
        self.assertEqual(g.validate(src, a, data, stamp, 5), original)
        self.assertRaises(ValueError, g.validate, src, a, data, stamp, -5)
        for extra in ("M2", "M3"):
            bad = copy.deepcopy(original)
            bad[extra][0][1] += 5
            bad[extra][0][3] += 5
            data, stamp = place.insert(src, bad)
            self.assertRaises(ValueError, g.validate, src, a, data, stamp, 5)


if __name__ == "__main__":
    unittest.main()
