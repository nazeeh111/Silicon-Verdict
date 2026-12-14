"""Counterexamples to a match based on counts, color balance or loads alone."""

import unittest
from collections import Counter

from . import graph as g
from . import network as n


def sample():
    # Identical sizes but asymmetric because all port names are fixed.
    left = Counter(
        {
            g.edge("n", 130, 400, "a", "b", "x", "b"): 2,
            g.edge("n", 130, 400, "x", "b", "y", "b"): 1,
            g.edge("p", 130, 720, "y", "c", "out", "c"): 1,
        }
    )
    mapping = {"a": "a", "b": "b", "c": "c", "out": "out", "x": "j", "y": "i"}
    right = Counter({g.rename(k, mapping): v for k, v in left.items()})
    return left, right, {"a", "b", "c", "out"}, mapping


class Channels(unittest.TestCase):
    def test_finger_expansion(self):
        line = "X1 D G S B sg13_lv_nmos w=0.84u l=130n ng=2 ad=0 as=0 pd=0 ps=0 m=1"
        device, count, _ = g.device(line.split())
        self.assertEqual(count, 2)
        self.assertEqual(device[1:3], (130, 420))
        for x in ("w=0.845u", "w=0.84p", "w=0.8401u"):
            self.assertRaises(ValueError, g.device, line.replace("w=0.84u", x).split())
        self.assertRaises(ValueError, g.device, line.replace("m=1", "m=3").split())
        self.assertEqual(g.edge(*device), g.edge(*device[:-2], *device[-2:][::-1]))

    def test_unambiguous(self):
        left, right, ports, mapping = sample()
        detected, h = g.match(left, right, ports)
        self.assertEqual(detected, mapping)
        self.assertEqual(h[-1], [6, 1])
        alt = Counter(dict(reversed(list(right.items()))))
        self.assertEqual(g.match(left, alt, ports)[0], mapping)
        for bad in (
            dict(mapping, x="i", y="j"),
            dict(mapping, b="c", c="b"),
            dict(mapping, x="i"),
        ):
            self.assertRaises(ValueError, g.verify, left, right, bad, ports)

    def test_symmetry_and_width(self):
        left, right, ports, mapping = sample()
        key = next(iter(right))
        other = Counter(right)
        n1 = other.pop(key)
        other[key[:2] + (key[2] + 5,) + key[3:]] = n1
        self.assertRaises(ValueError, g.match, left, other, ports)
        self.assertRaises(ValueError, g.verify, left, other, mapping, ports)
        # The port-free output ends are interchangeable.
        both = Counter({g.edge("n", 130, 400, "a", "b", k, "b"): 1 for k in ("x", "y")})
        self.assertRaisesRegex(ValueError, "symmetric", g.match, both, both, {"a", "b"})

    def test_parallel_capacitors(self):
        text = (
            "X0 q a b b sg13_lv_nmos ad=1p as=2p pd=3u ps=4u w=0.74u l=0.13u\n"
            "C0 q a 0.1f\nC1 a q 0.05f\nC2 b q 0 ; **FLOATING\n"
        )
        baseline = n.Extracted(text)
        changed = n.Extracted(text.replace("0.1f", "0.02f").replace("0.05f", "0.13f"))
        result = n.changes(baseline, changed)
        self.assertEqual(result["removed"], 2)
        self.assertEqual(result["changed_common_value"], 0)
        self.assertEqual(result["incident_nets"], {"same": 3})
        self.assertEqual(n.ff(baseline.incident["q"]), "0.150000000")
        for old, new in (("C2", "C4"), (" q a 0", " a a 0"), ("FLOATING", "unknown")):
            self.assertRaises(ValueError, n.Extracted, text.replace(old, new))
