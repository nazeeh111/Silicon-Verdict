"""Small exhaustive controls and malformed certificates for the suite search."""

import itertools
import random
import unittest

from .model import FULL
from .receipts import check_suite, read, read_tables
from .short import cells_by_coverage, minimize


class Cover(unittest.TestCase):
    def test_empty_and_uncovered(self):
        with self.assertRaisesRegex(ValueError, "empty"):
            minimize({}, 0)
        with self.assertRaisesRegex(ValueError, "no cover"):
            minimize({2: (2, 3)}, 3)

    def test_not_every_minimum_has_a_matching_packing(self):
        # Any two cases are compatible, yet no single trial covers all three.
        table = {3: (1, 2), 5: (2, 3), 6: (4, 5)}
        trials, proof = minimize(table, 7)
        self.assertEqual(len(trials), 2)
        self.assertIsNone(proof["incompatible_indices"])

    def test_small_cases_by_exhaustion(self):
        rng = random.Random(738179)
        for _ in range(128):
            n = rng.randint(1, 6)
            target = (1 << n) - 1
            sets = {rng.randint(1, target * 2) for _ in range(8)}
            sets.update(1 << i for i in range(n))
            table = {s: (s, s + 1) for s in sets}

            def enough(group, n=n):
                return all(any(s & (1 << i) for s in group) for i in range(n))

            best = next(
                k
                for k in range(1, n + 1)
                if any(enough(g) for g in itertools.combinations(sets, k))
            )
            suite, proof = minimize(table, target)
            self.assertEqual(best, len(suite))
            self.assertTrue(enough([s for s, _ in suite]))
            pack = proof["incompatible_indices"]
            if pack is not None:
                self.assertEqual(len(set(pack)), best)
                self.assertTrue(all(sum((s >> i) & 1 for i in pack) <= 1 for s in sets))

    def test_partition_includes_empty_and_boundary_words(self):
        last = 1 << 65535
        parts = cells_by_coverage([(0, 3), (2, 2 | last), (3, 0)])
        self.assertEqual(parts, {0: FULL ^ (3 | last), 1: 1, 5: 2, 4: last})

    def test_receipt_rejects_changed_scope_and_evidence(self):
        _, common, rows = read_tables()
        valid = read("diagnostic.json")
        self.assertEqual(check_suite(valid, common, rows), 11)
        for change in [
            lambda d: d.update(hardware=True),
            lambda d: d["targets"].reverse(),
            lambda d: d["supplemental_indices"].pop(),
            lambda d: d["partitions"][1].update(changes=d["partitions"][0]["changes"]),
            lambda d: d["diagnostic"]["any_pair"]["coverage"].__setitem__(0, [-1]),
            lambda d: d["supplement"]["one_bit"].update(
                incompatible_indices=[0, 0, 0, 0]
            ),
            lambda d: d["diagnostic"]["one_bit"]["hex"].reverse(),
        ]:
            data = read("diagnostic.json")
            change(data)
            with self.assertRaises(ValueError):
                check_suite(data, common, rows)


if __name__ == "__main__":
    unittest.main()
