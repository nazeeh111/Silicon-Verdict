"""Physical network controls and deliberate certificate corruptions."""

import struct
import unittest
from fractions import Fraction as F
from itertools import product

from . import check as c
from . import network as g


def example():
    graph = {
        ("i", "a"): 15,
        ("a", "b"): 21,
        ("b", "o"): 35,
        ("i", "o"): 7,
        ("b", "j"): 14,
        ("a", "j"): 18,
        ("f", "u"): 71,
    }
    return g.Network(("i", "o", "j"), set("iojabful"), graph)


class Bounds(unittest.TestCase):
    def test_no_interior(self):
        t = g.Network(("i", "o"), set("io"), {("i", "o"): 27})
        record = t.certify(["i"], b"")
        self.assertEqual(c.bounds(record), (27 * g.Q**2, (27 * g.Q**2,) * 2))

    def test_both_limits(self):
        net = example()
        self.assertEqual(len(net.isolated), 3)
        # 54a-21b=15, -21a+70b=0
        a = F(15 * 70, 54 * 70 - 21**2)
        b = F(21, 70) * a
        value = (7 + 15 * (1 - a)) * g.Q**2
        for x, y in product((0, round(a * g.Q), g.Q), (0, round(b * g.Q), g.Q)):
            row = net.certify(["i"], struct.pack("<II", x, y))
            clamped, (l, h) = c.bounds(row)
            self.assertEqual(clamped, 22 * g.Q**2)
            self.assertLessEqual(l, value)
            self.assertGreaterEqual(h, value)
            if (x, y) == (round(a * g.Q), round(b * g.Q)):
                self.assertLess(h - l, 1000)
                bad = {**row, "effective": [l + 1, h]}
                with self.assertRaises(ValueError):
                    c.bounds(bad)

    def test_open_island_and_series(self):
        graph = g.Network(
            ("i", "o"), set("ioxy"), {("i", "x"): 30, ("x", "o"): 30, ("i", "y"): 10}
        )
        self.assertEqual(
            c.bounds(graph.certify(["i"], struct.pack("<II", g.Q // 2, g.Q))),
            (40 * g.Q**2, (15 * g.Q**2,) * 2),
        )

    def test_simultaneous(self):
        g1 = g.Network(("i", "j", "o"), set("ijo"), {("i", "j"): 70, ("j", "o"): 2})
        self.assertEqual(c.bounds(g1.certify(["i", "j"], b""))[0], 2 * g.Q**2)

    def test_parse_and_inventory(self):
        for token in ("-1a", "1t", "0.000001f", "NaN", "invalid"):
            with self.assertRaises(ValueError):
                g.units(token)
        self.assertEqual(g.units("1.23456p"), 123456000)
        self.assertEqual(g.units("0"), 0)
        for buf in (bytes(4), bytes(12), struct.pack("<II", g.Q + 1, 0)):
            with self.assertRaises(ValueError):
                example().certify(["i"], buf)
        with self.assertRaises(ValueError):
            g.Network(("p", "q"), set("pq"), {("p", "q"): -1})
        with self.assertRaises(ValueError):
            example().certify(["b"], bytes(8))

    def test_interval_decisions(self):
        r = example().certify(["i"], bytes(8))
        self.assertEqual(c.delta(r, r)["direction"], "unresolved")
        t = g.Network(("p", "q"), set("pq"), {("p", "q"): 1}).certify(["p"], b"")
        self.assertEqual(c.delta(t, t)["direction"], "equal")
