"""Inputs, scoring boundary and strong state-conditioned baseline controls."""

import unittest
from decimal import Decimal as D

from manufacturing.records import digest

from . import conditioned as lib
from . import forecast as f


class Conditional(unittest.TestCase):
    def test_simple(self):
        x = list(map(D, ("0", "2", "5")))
        y = list(map(D, ("2", "7")))
        z = [[D(2), D(7)], [D(6), D(21)], [D(12), D(42)]]
        for t, c, expected in (
            ("0", "2", "2"),
            ("5", "7", "42"),
            ("2", "7", "21"),
            ("2.5", "3.4", "11.9"),
        ):
            self.assertEqual(lib.interpolate(x, y, z, D(t), D(c)), D(expected))
        self.assertIsNone(lib.interpolate(x, y, z, D(-1), D(7)))
        self.assertIsNone(lib.interpolate(x, y, z, D(1), D(8)))
        with self.assertRaises(ValueError):
            lib.interpolate(x, y, z[:-1], D(1), D(3))
        with self.assertRaises(ValueError):
            lib.interpolate(x[::-1], y, z, D(1), D(3))

    def test_identical_inputs(self):
        self.assertEqual(f.pair("natural", "byte", 1), (31, 0x0F0F0F0F, 0x70F0F0F0))
        self.assertEqual(f.pair("natural", "modular", 0), (31, 0xE10F0F0F, 0x9EF0F0F0))
        for group in f.JOBS:
            cases = f.entries(group)
            self.assertEqual(len(cases), 8)
            for cls in {x["class"] for x in cases.values()}:
                (k, a, q), (other, b, r) = (f.pair(group, cls, l) for l in (0, 1))
                self.assertEqual(k, other)
                self.assertEqual((a + q) % 2**32, (b + r) % 2**32)
                self.assertEqual(a ^ q, b ^ r)
                change = 0 if group == "clamp" else 1 << 29
                self.assertEqual(a ^ b, q ^ r)
                self.assertEqual(a ^ b, change)
        self.assertEqual(f.pair("typical", "31", 0), (31, 0x341697A6, 0x4BE96859))
        self.assertEqual(f.pair("slow", "32", 1), (32, 0xD82007E9, 0x27DFF816))
        for level in (2, -1, True):
            with self.assertRaises(ValueError):
                f.pair("natural", "byte", level)

    def test_scheduled_population(self):
        doc = f.load()
        self.assertEqual(
            digest(f.FORECAST.read_bytes()),
            "b1af7bc177338694bf9777ed656ac56fb243b67b6d41a070172938df37cee654",
        )
        self.assertEqual(len(doc["cases"]), 40)
        self.assertEqual(len({r["input_sha256"] for r in doc["cases"].values()}), 40)
        new = set()
        for key, row in doc["cases"].items():
            declared = f.entries(row["set"])[key]
            self.assertEqual(declared, {k: row[k] for k in declared})
            if row["set"] in ("typical", "fast", "slow"):
                self.assertFalse(row["overlap"])
                new.add((row["a"], row["q"]))
        self.assertEqual(len(new), 12)
        for name, prior, model in (
            ("tt", -8904.5, -4718),
            ("ff", -6098.0, -3484),
            ("ss", -14302.5, -6200),
        ):
            self.assertEqual(
                doc["predictions"][name]["delta_fs"],
                {"constant": 0, "prior": prior, "liberty": model},
            )


if __name__ == "__main__":
    unittest.main()
