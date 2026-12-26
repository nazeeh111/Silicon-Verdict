"""Test the task boundary against a bitwise interpreter that never calls the HDL."""

import random
import unittest

from .. import program, rtl, vectors
from . import frame as F


class FourTerms(unittest.TestCase):
    def test_population(self):
        frame, jobs = F.inputs()
        self.assertEqual(len(jobs), 190)
        self.assertEqual([len(F.jobs(k)) for k in "abc"], [56, 64, 70])
        self.assertEqual(len(frame["labels"]), 24)
        self.assertEqual(
            sum(not k for g in frame["labels"].values() for k in g.values()), 24
        )
        for p, m in F.TASKS:
            table = frame["labels"][F.task(p, m)]
            self.assertEqual(set(table), set(F.METHODS))
            for k, j in table.items():
                if not j:
                    self.assertEqual(p, 0)
                    self.assertIn(k, ("sparse", "dense", "shift"))
                    self.assertIsNone(F.source(p, m, k))
                    continue
                text = F.source(p, m, k)
                self.assertEqual(jobs[j], (p, m, text))
                self.assertNotIn("always", text)
                self.assertIn(F.term(p), text)
                self.assertIn(f"[{rtl.width(p + 1) - 1}:0] x", text)
                for b in (True, False):
                    ref = F.oracle(p + 1, m, b)
                    self.assertIn(f"x[{8 * (3 + p)}+:8]", ref)

    def test_all_columns(self):
        rng = random.Random(142931)
        for p, m in F.TASKS:
            q = p + 1
            samples = list(vectors.rows(q)[:64]) + [
                rng.randbytes(q + 3) for _ in range(64)
            ]
            for word in samples:
                # Read scalar truth table rows independently; D never participates
                # in inversion or a product.
                ref = word[-1]
                for i in range(8):
                    row = sum(((w >> i) & 1) << j for j, w in enumerate(word[:-1]))
                    ref += program.bits(p, m, row) << i
                self.assertEqual(F.scalar(q, m, word), ref)
                self.assertGreaterEqual(ref, 0)
                self.assertLessEqual(ref, 1020)
                self.assertEqual(
                    F.scalar(q, m, word[:-1] + b"\xff")
                    - F.scalar(q, m, word[:-1] + b"\0"),
                    255,
                )
            lines = F.mixed(q, m).splitlines()
            self.assertEqual(len(lines), 4096)
            for i in (0, 1, 63, 128, 4095):
                word = vectors.rows(q)[i]
                self.assertEqual(
                    int(lines[i], 16),
                    (F.scalar(q, m, word) << (8 * len(word)))
                    + int.from_bytes(word, "little"),
                )

    def test_domains(self):
        for p, m, k in [
            (True, 0, "split"),
            (3, 0, "split"),
            (2, 8, "twolevel"),
            (0, 1, "other"),
        ]:
            with self.assertRaises(ValueError):
                F.source(p, m, k)
        with self.assertRaises(ValueError):
            F.jobs("d")
        with self.assertRaises(ValueError):
            F.scalar(3, 0, b"\x00" * 4)


if __name__ == "__main__":
    unittest.main()
