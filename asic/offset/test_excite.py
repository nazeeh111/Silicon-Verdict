"""Logic support controls using all word inputs and changed path identities."""

import unittest
from copy import deepcopy
from itertools import product

from . import excite as x


class Stimuli(unittest.TestCase):
    def test_truth_table(self):
        planes = [v.to_bytes(8192, "little") for v in x.expected_planes()]
        for a, b in product(range(256), repeat=2):
            idx = a + 256 * b
            parsed = sum(
                ((data[idx // 8] >> (idx % 8)) & 1) << j
                for j, data in enumerate(planes)
            )
            # Independent expansion of the two factors.
            self.assertEqual(
                parsed, (a + (a << 2) + (a << 4) + b + (b << 3) + (b << 4)) & 255
            )
        self.assertEqual(x.words_for("rise")[0], 716)
        self.assertEqual(x.words_for("fall")[0], 717)

    def test_masks(self):
        for direction, bits in (("rise", x.FULL ^ x.BITS[0]), ("fall", x.BITS[0])):
            summary = x.mask_stats(bits, direction)
            self.assertEqual(summary["count"], 32768)
            self.assertEqual((summary["example"], summary["reference"]), (1, 32))
            empty = x.mask_stats(x.FULL ^ bits, direction)
            self.assertEqual((empty["example"], empty["reference"]), (0, 0))
            h = x.combine({"both": [(bits, bits, bits), (bits, bits, 0)]}, direction)[
                "both"
            ]
            self.assertEqual(h["settled"]["count"], 32768)
            self.assertIsNone(h["robust"]["first"])

    def test_cancellation(self):
        terms = [
            {"p": (1, (82, 121)), "r": (1, (5, 11))},
            {"p": (1, (82, 121)), "s": (1, (27, 31))},
        ]
        self.assertEqual(x.interval((-1, terms[0]), (1, terms[1])), [16, 26])
        with self.assertRaisesRegex(ValueError, "drift"):
            x.interval((1, terms[0]), (-1, {"p": (1, (82, 120))}))
        self.assertEqual(
            [x.order(b) for b in ([1, 2], [-1, 1], [0, 2], [-2, 0], [-2, -1])],
            [1, 0, 0, 0, -1],
        )

    def test_one_gate(self):
        # Inputs range over every two-pin Boolean transition. A switching
        # side input must invalidate the stronger single-input condition.
        net = object.__new__(x.Network)
        net.state = {80: "source", 0: "sample"}
        net.pins = {
            "source": {"Q": "a"},
            "g": {"A": "a", "B": "b", "X": "z"},
            "sample": {"D": "z"},
        }
        net.drivers = {"a": "source", "z": "g"}
        net.out = {"source": "Q", "g": "X"}
        row = {
            "startpoint": "source/Q",
            "endpoint": "sample/D",
            "source_path": [
                {"pin": pin, "sv_transition": "^"}
                for pin in ("source/Q", "g/A", "g/X", "sample/D")
            ],
        }

        def mask(a):
            return x.FULL if a else 0

        for b0, b1 in product((0, 1), repeat=2):
            values = {
                "a": (x.BITS[0], x.FULL ^ x.BITS[0], 0),
                "b": (mask(b0), mask(b1), mask(b0 == b1)),
                "z": (x.BITS[0] & mask(b0), (x.FULL ^ x.BITS[0]) & mask(b1), 0),
            }
            _, settled, robust, _ = net.trace(row, 0, "rise", values)
            self.assertEqual(bool(settled), bool(b1))
            self.assertEqual(bool(robust), bool(b0 and b1))
        for place, field, value in (
            (0, "pin", "g/X"),
            (1, "pin", "g/B"),
            (2, "sv_transition", "v"),
            (3, "pin", "g/D"),
        ):
            changed = deepcopy(row)
            changed["source_path"][place][field] = value
            with self.assertRaises((ValueError, KeyError)):
                net.trace(changed, 0, "rise", values)
        with self.assertRaises(ValueError):
            net.trace(row, 0, "fall", values)


if __name__ == "__main__":
    unittest.main()
