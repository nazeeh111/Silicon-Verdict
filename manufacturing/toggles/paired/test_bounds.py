"""Check paired enclosures against exact solutions, including signed cancellation."""

import copy
import itertools
import random
import struct
import subprocess
import tempfile
import unittest
from fractions import Fraction as Q
from pathlib import Path

from .. import direct, forms
from . import bounds as b
from . import run


def graph(seed):
    r = random.Random(seed)
    inner = [(0, 1, 3), (1, 2, 5), (0, 2, 1), (3, 4, 1)]
    # A triangle, one identical component and a singleton. Vary ports,
    # source shunts and anchors, but keep all mutual edges fixed.
    diag = [2, 3, 2, 4, 3, 1]
    for i, j, c in inner:
        diag[i] += c
        diag[j] += c
    pins = {}
    for k in range(3):
        ports = [[j, r.randint(1, 4)] for j in (0, 1, 2, 5) if r.randrange(4)]
        ports += [[3 + (k % 2), k + 1]]
        pins[str(k)] = [sum(v for j, v in ports) + r.randint(5, 8), ports]
        for j, w in ports:
            diag[j] += w
    return {
        "floating": list("abcdef"),
        "diagonal": diag,
        "mutual": inner,
        "direct": [(0, 1, r.randint(1, 5))],
        "sources": pins,
    }


class Bounds(unittest.TestCase):
    def test_components(self):
        for seed in range(9):
            a, c = graph(seed), graph(seed + 2)
            ga, gc = b.Network(a), b.Network(c)
            ma, mc = forms.derive(a), forms.derive(c)
            ta, tc = direct.terms(a), direct.terms(c)
            results, stats = b.screen(ga, gc)
            self.assertEqual(stats["same_coupled"], 1)
            exact = b.exact_delta(ga, gc)
            b.check_forms(ma, mc, results, exact)
            for x in itertools.product((-1, 0, 1), repeat=3):
                u, v = direct.values(a, ta, x), direct.values(c, tc, x)
                truth = u[-1] - v[-1]
                self.assertEqual(b.outward(exact, x), (truth, truth))
                lo = b.outward(results["floor"], x)[0]
                hi = b.outward(results["ceiling"], x)[1]
                self.assertLessEqual(u[3] - v[4], lo)
                self.assertLessEqual(lo, truth)
                self.assertLessEqual(truth, hi)
                self.assertLessEqual(hi, u[4] - v[3])
                previous = None
                for t in b.STEPS:
                    q = b.outward(results[f"single-{t}"], x)
                    p = b.outward(results[f"paired-{t}"], x)
                    self.assertEqual(b.refine(q, p), p)
                    self.assertLessEqual(p[0], truth)
                    self.assertLessEqual(truth, p[1])
                    if previous:
                        self.assertEqual(b.refine(previous, p), p)
                    previous = p
            wrong = copy.deepcopy(results)
            wrong["paired-1"][1, 2] = (Q(10**6), Q(10**6))
            self.assertRaises(ValueError, b.check_forms, ma, mc, wrong, exact)

    def test_cancellation_and_rejection(self):
        g = graph(42)
        a = b.Network(g)
        results, stats = b.screen(a, a)
        self.assertTrue(all(not tab for tab in results.values()))
        self.assertEqual(stats["coupled"], stats["same_coupled"])
        self.assertEqual(b.exact_delta(a, a), {})
        h = copy.deepcopy(g)
        h["mutual"] = h["mutual"][:-1]
        self.assertRaises(ValueError, b.screen, a, b.Network(h))
        h = copy.deepcopy(g)
        h["floating"] = h["floating"][::-1]
        self.assertRaises(ValueError, b.exact_delta, a, b.Network(h))
        h["diagonal"][5] = 0
        self.assertRaises(ValueError, b.Network, h)
        self.assertRaises(ValueError, b.refine, (0, 1), (2, 3))
        self.assertEqual(run.get_sign((-1, 0)), 0)
        self.assertEqual(run.get_sign((0, 2)), 0)
        pairs = [(0, 1), (0, 2), (1, 2)]
        self.assertEqual(run.classify(pairs, (-1, -1, 0), 3), 0)
        self.assertIsNone(run.classify(pairs, (0, -1, 1), 3))
        self.assertIsNone(run.classify(pairs, (1, -1, 1), 3))

    def test_native_rounding(self):
        states = list(itertools.product((-1, 0, 1), repeat=2))
        source = {
            str(i): tuple(
                sum(1 << k for k, v in enumerate(states) if v[i] == d) for d in (-1, 1)
            )
            for i in range(2)
        }
        poly = {
            (0, 0): (Q(1, 3), Q(6, 7)),
            (1, 1): (-1, 0),
            (0, 1): (-Q(2, 3), Q(2, 5)),
        }
        maps = {key: poly for key in run.SCORES}
        with tempfile.TemporaryDirectory() as folder:
            exe = run.executable(Path(folder))
            raw, norm = run.pack(maps, source)
            self.assertTrue(all(0 < v < 2**63 for v in norm))
            results = subprocess.run(
                [exe], check=True, input=raw, capture_output=True
            ).stdout
            self.assertEqual(len(results), 65536 * run.ROW.size)
            for index, x in enumerate(states):
                lo, hi = b.outward(poly, x)
                data = run.unpack(run.ROW.unpack_from(results, run.ROW.size * index))
                for a, z in data.values():
                    self.assertTrue(0 <= lo * run.SCALE - a < 3)
                    self.assertTrue(0 <= z - hi * run.SCALE < 3)
            for corrupt in (
                raw[:-1],
                raw + b"x",
                raw[: 8 + 32768] + b"\xff\xff" + raw[10 + 32768 :],
                struct.pack("<II", 1, 2),
            ):
                outcome = subprocess.run(
                    [exe], input=corrupt, capture_output=True, check=False
                )
                self.assertEqual(outcome.returncode, 2)
            maps["exact"] = {
                (0, 0): (Q(2**62, run.SCALE), Q(2**62, run.SCALE)),
                (1, 1): (Q(2**62, run.SCALE), Q(2**62, run.SCALE)),
            }
            self.assertRaises(ValueError, run.pack, maps, source)


if __name__ == "__main__":
    unittest.main()
