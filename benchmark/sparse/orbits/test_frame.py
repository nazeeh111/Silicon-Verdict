"""Independent orbit coverage and exact-input validation before inference."""

import hashlib
import unittest
from collections import Counter
from itertools import combinations

from . import fixed, frame, run, witness


def closure(x, y):
    """Generate from single-bit flips and adjacent swaps, without frame.group()."""
    seen = set()
    todo = [(x, y)]
    while todo:
        u, v = todo.pop()
        key = tuple(sorted([min(u, u ^ 255), min(v, v ^ 255)]))
        if key in seen:
            continue
        seen.add(key)

        def reindex(w, p):
            return sum(((w >> p(r)) & 1) << r for r in range(8))

        for perm in (
            lambda r: r ^ 1,
            lambda r: r ^ 2,
            lambda r: r ^ 4,
            lambda r: (r & 4) + 2 * (r & 1) + ((r & 2) >> 1),
            lambda r: (r & 1) + 2 * (r & 2) + ((r & 4) >> 1),
        ):
            todo.append((reindex(u, perm), reindex(v, perm)))
    return seen


class Classes(unittest.TestCase):
    def test_independent_census(self):
        book = frame.checked()
        eligible = set()
        for a, b in combinations(sorted(set(range(1, 128)) - {85, 51, 15}), 2):
            outputs = [((a >> i) & 1) + 2 * ((b >> i) & 1) for i in range(8)]
            if all(
                any(outputs[i] != outputs[i ^ j] for i in range(8)) for j in (1, 2, 4)
            ):
                eligible.add((a, b))
        self.assertEqual(len(eligible), 7596)
        kept = closure(150, 232)
        self.assertEqual(set(map(tuple, book["excluded"])), kept)
        self.assertEqual(len(book["cases"]), 257)
        for row in book["cases"]:
            orbit = closure(*row["outputs"])
            a, b = row["class"]
            self.assertEqual(min(orbit), (a, b))
            self.assertEqual(len(orbit), row["members"])
            self.assertFalse(orbit & kept)
            kept.update(orbit)
            h = hashlib.sha256(f"sv-orbits-v1|{a}|{b}".encode()).hexdigest()
            u, v = sorted(orbit)[int(h[:32], 16) % len(orbit)]
            t = int(h[32:34], 16)
            if t & 1:
                u = 255 - u
            if t & 2:
                v = 255 - v
            if t & 4:
                u, v = v, u
            self.assertEqual([u, v], row["outputs"])
        self.assertEqual(kept, eligible)

    def test_frequencies(self):
        self.assertEqual(len(run.SHAPES), 11)
        for name, even, odd in (
            ("original", 1, 1),
            ("uniform", 2, 2),
            ("weighted", 3, 1),
            ("opposite", 1, 3),
        ):
            indices = run.rows(name)
            self.assertEqual(sorted(indices), indices)
            self.assertEqual(
                Counter(indices), {i: (odd if i % 2 else even) for i in range(8)}
            )

    def test_negative_control(self):
        # (x & y, y & z) costs 20, even if an oracle incorrectly claims 21.
        a, b = 0xAA & 0xCC, 0xCC & 0xF0
        with self.assertRaisesRegex(ValueError, "violated lower bound"):
            fixed.verify({(a, b): 21})
        sol = {"gates": [[0, 1, 0], [1, 2, 0]], "roots": [6, 8], "charge": 20}
        self.assertEqual(witness.check((a, b), sol), 20)
        with self.assertRaisesRegex(ValueError, "wrong answer"):
            witness.check((a, b), {**sol, "roots": [7, 8]})
        with self.assertRaisesRegex(ValueError, "price"):
            witness.check((a, b), {**sol, "charge": 19})
