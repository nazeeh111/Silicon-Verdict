"""Check the real comparison groups, repeated terms, values and imbalance."""

import unittest
from collections import Counter
from decimal import Decimal

from . import paired


class Paired(unittest.TestCase):
    def test_locked(self):
        header = paired.header()
        self.assertEqual(header["order"], {"bare": "ABBA", "filled": "BAAB"})
        src = paired.references()
        gds = {
            d
            for k, group in header["gds"].items()
            for c, d in group.items()
            if src[k][c]["gds"] == d
        }
        self.assertEqual(len(gds), 4)
        self.assertEqual(
            [src[k][key]["capacitors"] for k in ("bare", "filled") for key in "AB"],
            [233013, 233003, 229647, 229635],
        )
        self.assertEqual(header["decision"], "HOLD")

    def test_distances(self):
        a = (Counter({"n m 20a": 2, "r k 1f": 1}), Counter({"20a": 2, "1f": 1}))
        b = (Counter({"n m 20a": 1, "n r -3f": 1}), Counter({"20a": 1, "-3f": 1}))
        c = paired.terms([a, b, b, a])
        self.assertEqual(
            list(map(Decimal, c["printed_fF"])),
            [Decimal(x) for x in ("1.04", "-2.98", "-2.98", "1.04")],
        )
        self.assertEqual(
            c["terms"],
            {
                "01": [2, 1],
                "02": [2, 1],
                "03": [0, 0],
                "12": [0, 0],
                "13": [1, 2],
                "23": [1, 2],
            },
        )
        with self.assertRaises(ValueError):
            paired.terms([a, b, a])


if __name__ == "__main__":
    unittest.main()
