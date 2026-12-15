"""Controls for the separate descriptive accounting."""

import unittest
from fractions import Fraction

import decomposition as d


class Allocation(unittest.TestCase):
    def test_exact(self):
        self.assertEqual(
            d.incurred(9, 10, 13),
            {
                "menu": Fraction(100, 9),
                "selection": Fraction(100, 3),
                "total": Fraction(400, 9),
            },
        )
        for triple in ((0, 1, 2), (7, 5, 9), (7, 9, 8)):
            with self.assertRaises(ValueError):
                d.incurred(*triple)

    def test_different_graphs(self):
        a = {"mapped": "g", "rtl": "one", "mapped_fs": 130, "target": 161}
        b = {**a, "rtl": "two", "target": 157}
        choice = {"select": "a", "partners": ["a", "b"], "mapped_fs": [130, 130]}
        options = {"a": a, "b": b}
        self.assertEqual(d.offered(options, choice), (157, 161, True))
        with self.assertRaisesRegex(ValueError, "ideal"):
            d.offered(options, {**choice, "select": "b"})
        with self.assertRaisesRegex(ValueError, "duplicate"):
            d.offered({"a": a, "b": a}, choice)

    def test_fixed_partition(self):
        result = d.evaluate()
        groups = result["groups"]
        self.assertEqual([g["n"] for g in groups.values()], [88, 47, 41])
        for a, b in (("split", "learned"), ("adaptive", "split")):
            for field in ("menu", "selection", "total"):
                key = a + "_minus_" + b
                value = groups["all"]["contrasts"][key][field]
                self.assertAlmostEqual(
                    value,
                    sum(
                        g["n"] * g["contrasts"][key][field]
                        for n, g in groups.items()
                        if n != "all"
                    )
                    / 88,
                )
        self.assertEqual(groups["all"]["policies"]["learned"]["same_graph"], 13)
        self.assertEqual(groups["all"]["policies"]["split"]["best_missing"], 39)


if __name__ == "__main__":
    unittest.main()
