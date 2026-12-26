"""Cross-check the registered population, packed truth and arbitrary-state model."""

import itertools
import unittest
from copy import deepcopy

from . import domain as D
from . import frame as F


class Population(unittest.TestCase):
    def test_frame(self):
        document, records = F.inputs()
        self.assertEqual(
            F.PAIRS, ((1, 4), (2, 3), (1, 5), (1, 6), (2, 5), (3, 4), (1, 7), (3, 5))
        )
        self.assertEqual(len(document["coefficients"]), 64)
        self.assertEqual(len({tuple(c) for c in document["coefficients"].values()}), 64)
        self.assertEqual(set(records), set(document["sources"]))
        for parts in [F.MAPS, F.ROUTES]:
            sequence = [j for phase in parts for j in F.jobs(phase)]
            self.assertEqual(sequence, list(records))
        for i, v in F.TASKS:
            c = F.coefficients(i, v)
            a, b = F.PAIRS[i]
            self.assertEqual(c[0], b if v % 2 else a)
            self.assertEqual(c[1], (a if v % 2 else b) * (-1 if v % 4 >= 2 else 1))
            self.assertEqual(c[2:], tuple((-k if v >= 4 else k) for k in c[:2][::-1]))
            self.assertIn(63 * sum(map(abs, c)), range(512, 1024))
            names = document["labels"][F.task(i, v)]
            self.assertEqual(set(names), set(F.METHODS))
            for method, j in names.items():
                self.assertEqual(records[j], (i, v, F.source(i, v, method)))
        for i, v in ((True, 0), (0, 8), (-1, 3)):
            with self.assertRaises(ValueError):
                F.coefficients(i, v)

    def test_encoding(self):
        for i, v in F.TASKS:
            c = F.coefficients(i, v)
            values = set()
            for samples in itertools.product((0, 1, 63), repeat=4):
                word = sum(a << (6 * k) for k, a in enumerate(samples))
                value = sum(
                    abs(k) * (a if k > 0 else 63 - a)
                    for a, k in zip(samples, c, strict=True)
                )
                self.assertEqual(D.scalar(c, word), value)
                values.add(value)
            self.assertEqual((min(values), max(values)), (0, 63 * sum(map(abs, c))))
            rows = F.mixed(i, v).splitlines()
            self.assertEqual(len(rows), 4096)
            for line in rows[::257]:
                self.assertEqual(len(line), 9)
                self.assertEqual(int(line[:3], 16), D.scalar(c, int(line[3:], 16)))

    def test_aliases(self):
        # The search variants happen to return an identical p=2, phase-zero cell.
        group = F.inputs()[0]["labels"]["f7v7"]
        self.assertEqual(group["sparse"], group["shift"])
        self.assertEqual(group["dense"], group["sparse"])
        self.assertNotEqual(group["contract"], group["sparse"])
        self.assertIn("p0 << 1", F.source(7, 7, "sparse"))


def pipeline():
    # Compute y[j]=x[j]&x[j+10] under a 24-bit launch and ten-bit capture.
    p = {"clk": [2], "rstn": [3], "x": list(range(4, 28)), "y": list(range(28, 38))}
    cells = [["$_DFF_P_", 50 + j, k, 2] for j, k in enumerate(p["x"])]
    cells += [["$_AND_", 80 + j, 50 + j, 60 + j] for j in range(10)]
    cells += [["$_DFF_P_", 28 + j, 80 + j, 2] for j in range(10)]
    return {"ports": p, "cells": cells}


class Proof(unittest.TestCase):
    def test_two_clocks(self):
        nodes, out = D.unroll(pipeline(), True)
        for index in [0, 1, 9, 11, 15, 255]:
            actual = D.evaluate(nodes, out, index)
            for lo in (0, 1, 273, 2047, 65535):
                word = index * 65536 + lo
                self.assertEqual(
                    sum(((z >> lo) & 1) << j for j, z in enumerate(actual)),
                    (word & (word >> 10)) & 1023,
                )
        for k, x, why in (
            (3, 4, "clock"),
            (2, 4, "unresolved"),
            (2, 28, "unresolved"),
            (1, 4, "driver"),
            (2, 889, "missing"),
        ):
            copy = pipeline()
            copy["cells"][-1][k] = x
            with self.assertRaisesRegex(ValueError, why):
                D.unroll(copy, True)

    def test_reject_unsupported(self):
        case = pipeline()
        for replacement in (
            ["other", 80, 50, 60],
            ["$_AND_", 80, 80, 60],
            ["$_AND_", 80, 2, 60],
            ["$_AND_", 80, "x", 60],
        ):
            view = deepcopy(case)
            view["cells"][24] = replacement
            with self.assertRaises(ValueError):
                D.unroll(view, True)
        with self.assertRaises(ValueError):
            D.unroll(case, False)
        with self.assertRaises(ValueError):
            D.evaluate([], [], 256)

    def test_reference(self):
        c = (3, -5, 5, -3)
        chunks, digest = D.reference(c)
        self.assertEqual(
            digest, "35472ee6eb23bb9313dcd026db209699e13feb4093ad47830a86d62de47f95d1"
        )
        self.assertEqual(len(chunks) * D.CHUNK, 16777216)
        for i, row in enumerate(chunks):
            for j in (0, 1, 4095, 4096, (31979 * i) & 65535, 65535):
                word = i * 65536 + j
                truth = sum(((z >> j) & 1) << b for b, z in enumerate(row))
                self.assertEqual(truth, D.scalar(c, word))
        with self.assertRaisesRegex(ValueError, "wrong bit"):
            D.check(pipeline(), True, c)

    def test_rare_minterm(self):
        # A defect confined to the last word must survive bit packing.
        nodes = []
        x = 2
        for i in range(2, 25):
            nodes.append((x, 2 * i))
            x = 2 * (24 + len(nodes))
        self.assertEqual(
            sum(D.evaluate(nodes, [x], i)[0].bit_count() for i in range(256)), 1
        )
        self.assertEqual(D.evaluate(nodes, [x], 255)[0], 1 << 65535)


if __name__ == "__main__":
    unittest.main()
