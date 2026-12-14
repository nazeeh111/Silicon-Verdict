import unittest
from random import Random
from .model import CORNERS, opening, gaps, pick, rank, union_envelope


def numbers(*ps):
    return {c: [[p * 1000, p * 1000] for p in ps] for c in CORNERS}


class Model(unittest.TestCase):
    C = {c: 1000_000 for c in CORNERS}

    def test_interleaving(self):
        b = numbers(1500, 1800, 1700, 1950)
        r = gaps(b, self.C, "direct")
        self.assertEqual(r["matched"], 150_000)
        self.assertEqual(r["common"], -100_000)
        self.assertIsNone(opening(b, self.C, "direct", 0))

    def test_ties(self):
        b = numbers(1370, 1380, 1430, 1500)
        self.assertIsNone(opening(b, self.C, "direct", 25))
        for c in CORNERS:
            b[c][2] = [1430001, 1460000]
        v = opening(b, self.C, "direct", 25)["tt"]
        self.assertEqual(
            v,
            {
                "lower_fs": 1405000,
                "upper_fs": 1405001,
                "midpoint_twice_fs": 2810001,
                "half_width_twice_fs": 1,
            },
        )
        self.assertIsNone(opening(b, self.C, "alternative", 0))
        b["ss"][0] = [1049950, 1120000]
        self.assertIsNone(opening(b, self.C, "direct", 25))
        self.assertGreater(gaps(b, self.C, "direct")["ignoring"], 50000)

    def test_two_views(self):
        a = numbers(2800, 2800, 2400, 2400)
        b = numbers(3200, 3300, 2775, 2790)
        self.assertTrue(all(opening(x, self.C, "alternative", 25) for x in (a, b)))
        self.assertIsNone(opening(union_envelope(a, b), self.C, "alternative", 25))
        self.assertGreater(
            rank(1, "direct", 7, 15, 65535), rank(1, "alternative", 0, 0, 0)
        )

    def test_lexicographic_selection(self):
        population = sorted(Random(50).sample(range(65536), 109))
        mask = sum(1 << i for i in population)
        self.assertEqual([pick(mask, i) for i in range(len(population))], population)
        for i in (-1, 109):
            with self.assertRaises(ValueError):
                pick(mask, i)


if __name__ == "__main__":
    unittest.main()
