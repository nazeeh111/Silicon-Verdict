"""Separate enumeration of sample and polarity. No EDA packages required."""

import hashlib
import json
import unittest

from ..fir import domain
from ..fir import frame as old
from ..program import sha
from . import frame as f
from . import synthesis as lab


class Frame(unittest.TestCase):
    def test_lottery_and_domains(self):
        doc, jobs = f.frozen()
        self.assertEqual(sha(f.FRAME), lab.POPULATION)
        self.assertEqual(len(jobs), 160)
        self.assertFalse(doc["physical"] or doc["approved"])
        winners = []
        for i in range(8):
            for sign in (0, 1):
                votes = [
                    (
                        hashlib.sha256(
                            ("polarity-v1|f" + str(i) + "v" + str(v)).encode("ascii")
                        ).digest(),
                        v,
                    )
                    for v in range(8)
                    if v >> 2 == sign
                ]
                winners.append((i, min(votes)[1]))
        self.assertEqual(winners, list(f.TASKS))
        for stages in (f.MAP, f.PLACE):
            keys = [j for phase in stages for j in f.group(phase)]
            self.assertEqual(len(keys), 160)
            self.assertEqual(set(jobs), set(keys))
        with self.assertRaises(ValueError):
            f.group("map-all")

    def test_only_one_polarity_changed(self):
        doc, jobs = f.frozen()
        old_doc = json.loads(old.FRAME.read_bytes())
        for i, v in f.TASKS:
            prev = old_doc["coefficients"][old.task(i, v)]
            a, b, c, d = prev
            name = f.name(i, v)
            self.assertEqual(doc["coefficients"][name], [a, b, c, -d])
            self.assertNotIn(
                doc["coefficients"][name], old_doc["coefficients"].values()
            )
            for tag, key in doc["aliases"][name].items():
                lines = jobs[key][2].splitlines()
                original = old.source(i, v, tag).splitlines()
                delta = [(x, y) for x, y in zip(lines, original, strict=True) if x != y]
                self.assertEqual(len(delta), 1)
                self.assertEqual(
                    sorted(x.split(" = ")[1] for x in delta[0]),
                    ["x[23:18];", "~x[23:18];"],
                )
                self.assertTrue(all("u3" in x for x in delta[0]))

    def test_signed_arithmetic(self):
        for i, v in f.TASKS:
            c = f.coefficients(i, v)
            bias = 63 * sum(-x for x in c if x < 0)
            self.assertIn(63 * sum(map(abs, c)), range(512, 1024))
            for t in range(64):
                for j in range(4):
                    self.assertEqual(domain.scalar(c, t << (6 * j)), bias + c[j] * t)
            for bits in (0, 63, (1 << 24) - 1, 0x67543A, 0x808080, 0xABCDEF):
                expected = sum(
                    abs(n) * (x if n > 0 else 63 - x)
                    for n, x in zip(
                        c, [(bits >> k) & 63 for k in (0, 6, 12, 18)], strict=True
                    )
                )
                self.assertEqual(domain.scalar(c, bits), expected)

    def test_sample_aliases(self):
        doc, _ = f.frozen()
        for r in doc["aliases"].values():
            self.assertEqual(len(r), 12)
            self.assertEqual(len(set(r.values())), 10)
            self.assertEqual(r["dense"], r["sparse"])
            self.assertEqual(r["shift"], r["sparse"])
        with self.assertRaises(ValueError):
            f.name(0, 0)
        self.assertEqual(len(f.mixed(0, 3).splitlines()), 4096)
        self.assertNotEqual(f.mixed(0, 3), old.mixed(0, 3))


if __name__ == "__main__":
    unittest.main()
