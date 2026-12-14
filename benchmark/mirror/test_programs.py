"""Symbolic byte arithmetic and independent frame checks. No EDA install needed."""

import csv
import itertools
import unittest
from hashlib import sha256

import programs as p


def coefficients(ops):
    factors = [(1, 0), (0, 1)]
    for op, a, b in ops:
        u, v = factors[a]
        if op in ("+", "-"):
            x, y = factors[b]
            s = 1 if op == "+" else -1
            u, v = u + s * x, v + s * y
        else:
            assert op in ("*", "<<")
            scale = b if op == "*" else 1 << b
            u, v = u * scale, v * scale
        factors.append((u % 256, v % 256))
    return factors[-1]


class Programs(unittest.TestCase):
    def test_frame(self):
        p.core_check()
        with p.TRAINING.open() as f:
            source = list(csv.DictReader(f))
        self.assertEqual(len(source), 96)
        earlier = {
            tuple(sorted(v))
            for d in (p.candidates.designs.TASKS, p.candidates.prior())
            for v in d.values()
        }
        earlier.update((int(s["task"][1:3]), int(s["task"][-2:])) for s in source)
        self.assertEqual(
            set(p.TASKS.values()),
            set(itertools.combinations(range(3, 32, 2), 2)) - earlier,
        )
        self.assertEqual(len(p.JOBS), 51 * 6)
        self.assertEqual(p.circuits.screen.SEEDS, (11, 29, 47))
        self.assertEqual(len(list(p.circuits.screen.transitions())), 346)

    def test_lineage(self):
        with p.SV4.joinpath("records/fpga.csv").open() as f:
            for r in csv.DictReader(f):
                graph = p.Graph(*p.candidates.PHASES["test"][r["task"]], r["method"])
                self.assertEqual(
                    sha256(graph.render().encode()).hexdigest(), r["rtl_sha256"]
                )
        self.assertEqual(
            p.Graph(17, 19, "shared").render(), p.Graph(17, 19, "joint").render()
        )
        self.assertNotEqual(
            p.Graph(5, 29, "shared").render(), p.Graph(5, 29, "joint").render()
        )

    def test_all(self):
        for x, y in p.TASKS.values():
            for method in p.METHODS:
                g = p.Graph(x, y, method)
                self.assertEqual(coefficients(g.ops), (x, y))
                self.assertEqual(g.adders, sum(q in ("+", "-") for q, a, b in g.ops))
            self.assertLessEqual(
                p.Graph(x, y, "joint").key, p.Graph(x, y, "shared").key
            )
        with self.assertRaises(ValueError):
            p.Graph(11, 21, "unsupported")

    def test_context(self):
        before = (p.flow.OUT, p.reader.Graph, p.circuits.Graph, p.circuits.TASKS)
        self.assertFalse(p.TASKS.keys() & p.candidates.designs.TASKS.keys())
        with p.tool_context():
            self.assertEqual(p.flow.OUT, p.OUT)
            self.assertIs(p.reader.Graph, p.Graph)
            self.assertIs(p.circuits.Graph, p.Graph)
            self.assertTrue(p.TASKS.keys() <= p.candidates.designs.TASKS.keys())
        self.assertEqual(
            (p.flow.OUT, p.reader.Graph, p.circuits.Graph, p.circuits.TASKS), before
        )
        self.assertFalse(p.TASKS.keys() & p.candidates.designs.TASKS.keys())

    def test_fault(self):
        graph = p.Graph(7, 31, "joint")
        graph.exhaustive()
        wrong = [*graph.ops, ("+", len(graph.ops) + 1, 0)]
        self.assertNotEqual(coefficients(wrong), (7, 31))
        graph.ops = wrong
        with self.assertRaisesRegex(ValueError, "arithmetic"):
            graph.exhaustive()


if __name__ == "__main__":
    unittest.main()
