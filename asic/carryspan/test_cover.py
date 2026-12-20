"""Small exhaustive lower bounds and an actual four-lane checkout."""

import itertools
import json
import unittest

from manufacturing.comparison import CORNERS

from . import assay, cover


def brute(demands, words):
    for count in range(1, len(words) + 1):
        for chosen in itertools.combinations(words, count):
            if all(any(cover.accepts(req, w) for w in chosen) for req in demands):
                return count
    raise AssertionError


class CoverTests(unittest.TestCase):
    def test_all_subsets(self):
        values = [
            cover.clause(bit, 0, y) for bit, y in itertools.product(range(4), range(2))
        ]
        for m in range(1, 1 << len(values)):
            demands = [term for i, term in enumerate(values) if m & (1 << i)]
            self.assertEqual(len(cover.envelope(demands)), brute(demands, range(16)))

    def test_all_two_lane_assignments(self):
        reqs = [
            cover.clause(bit, 0, y) for bit, y in itertools.product(range(2), range(2))
        ]
        groups = [[r for j, r in enumerate(reqs) if i & (1 << j)] for i in range(1, 16)]
        for a, b in itertools.product(groups, repeat=2):
            together = cover.matrix([a, b], False)
            split = cover.matrix([a, b], True)
            self.assertEqual(together["count"], brute(a + b, range(4)))
            self.assertEqual(
                split["count"], max(brute(a, range(4)), brute(b, range(4)))
            )
            self.assertLessEqual(split["count"], together["count"])

    def test_tight_example(self):
        reqs = [cover.clause(i, 0, e) for i, e in itertools.product(range(32), [0, 1])]
        self.assertEqual(len(cover.envelope(reqs)), 33)
        for bad in ([], [(3, 8)], [(0, 0)], [(True, 1)], [(33, 0)], [(2, False)]):
            with self.assertRaises(ValueError):
                cover.envelope(bad)

    def test_first_layout(self):
        views = {
            c: json.loads((assay.ROOT / f"carryspan-{c}.rpt").read_bytes())
            for c in CORNERS
        }
        for sign, launch in cover.SIGNS.items():
            record = cover.plan(views, 4, sign)
            for scheme in ("private", "broadcast"):
                rows = record[scheme]["q"]
                for c in CORNERS:
                    for j, cell in enumerate(views[c]["arithmetic"][sign][:128]):
                        bit = j % 32
                        expected = int(cell["end_direction"])
                        self.assertTrue(
                            any(
                                (((q[j // 32] + launch) >> bit) & 1) == expected
                                and (((q[j // 32] + 1 - launch) >> bit) & 1) != expected
                                for q in rows
                            )
                        )
        views["tt"]["bypass"]["rise"][0]["end_direction"] = "1"
        with self.assertRaises(ValueError):
            cover.plan(views, 4, "rise")


if __name__ == "__main__":
    unittest.main()
