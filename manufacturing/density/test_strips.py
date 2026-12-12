"""Spacing, overlap and GDS test cases for the rectangular geometry proof."""

import unittest
from struct import pack

from .stream import polygon, wire
from .strips import strips


class Parser(unittest.TestCase):
    def test_asymmetric(self):
        for points, ext in [
            ((200, 100, 200, 350), (10, 25)),
            ((200, 350, 200, 100), (25, 10)),
        ]:
            p = {
                0x0D02: b"\x00\x0a",
                0x0E02: b"\x00\x00",
                0x2102: pack(">H", 4),
                0x0F03: pack(">i", 80),
                0x1003: pack(">4i", *points),
                0x3003: pack(">i", ext[0]),
                0x3103: pack(">i", ext[1]),
            }
            self.assertEqual(wire(p), (160, 90, 240, 375))
        p[0x1003] = pack(">4i", 200, 350, 300, 100)
        with self.assertRaises(ValueError):
            wire(p)

    def test_reject_degenerate(self):
        row = {
            0x0D02: b"\x00\x0a",
            0x0E02: b"\x00\x00",
            0x1003: pack(">10i", 0, 0, 0, 5, 5, 5, 5, 0, 0, 0),
        }
        self.assertEqual(polygon(row), (0, 0, 5, 5))
        row[0x1003] = pack(">10i", 0, 0, 5, 5, 0, 5, 5, 0, 0, 0)
        with self.assertRaises(ValueError):
            polygon(row)

    def test_multiplicity(self):
        shapes = [
            (0, 0, 30, 20),
            (10, 10, 40, 40),
            (40, 10, 50, 40),
            (0, 0, 30, 20),
            (20, 50, 40, 55),
        ]

        def cover(data):
            return {
                (i, j) for a, b, c, d in data for i in range(a, c) for j in range(b, d)
            }

        with self.assertRaisesRegex(ValueError, "empty rectangle"):
            list(strips([(40, 10, 40, 50)]))
        emitted = list(strips(shapes))
        self.assertEqual(cover(shapes), cover(emitted))
        self.assertEqual(
            sum((c - a) * (d - b) for a, b, c, d in emitted), len(cover(shapes))
        )
