"""Cross-check the counts with a third method on complete smaller words."""

import unittest
from copy import deepcopy

from . import check, design


class Dual(unittest.TestCase):
    def test_count(self):
        for a, q, w in ((0, 0, 1), (109, 234, 1), (85, 170, 1), (0x308A, 0x434D, 2)):
            values = []
            for word in range(1 << (8 * w)):
                x = a ^ q ^ word
                d = min(design.distances(x, word)[:w])
                values.append(
                    (
                        d,
                        (((x + word) ^ (a + q)) & ((1 << (8 * w)) - 1)).bit_count(),
                        (q ^ word).bit_count(),
                        word,
                    )
                )
            peak = max(v[0] for v in values)
            counts = [sum(row[0] >= f for row in values) for f in range(5)]
            best = min(r[1:] for r in values if r[0] == peak)
            self.assertEqual((counts, peak, best), design.search(a, q, w))
            self.assertEqual((counts, peak, best), check.optimum(a, q, 8 * w))

    def test_example_and_changes(self):
        rows = design.load()["rows"]
        self.assertTrue(check.validate(rows))
        for key in ("a", "floor", "masks", "pairs_at_least", "tie"):
            altered = deepcopy(rows)
            r = altered[0]
            if type(r[key]) is list:
                r[key][0] ^= 1
            else:
                r[key] ^= 1
            with self.assertRaises(ValueError):
                check.validate(altered)

    def test_limits(self):
        doc = design.load()
        for i in (-1, 792, True):
            with self.assertRaises(ValueError):
                design.values(doc, i, False)
        for i in (0, 252, 261, 791):
            a, q = design.values(doc, i, False)
            b, r = design.values(doc, i, True)
            self.assertEqual((a ^ b, q ^ r), (0xFFFFFFFF, 0xFFFFFFFF))


if __name__ == "__main__":
    unittest.main()
