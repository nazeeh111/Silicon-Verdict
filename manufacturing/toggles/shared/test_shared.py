"""Small exact networks, full discrete stress and executable rejection cases."""

import itertools
import struct
import subprocess
import tempfile
import unittest
from fractions import Fraction as Q
from pathlib import Path

from ..paired.bounds import Network
from . import compute, decision
from . import edges as e
from . import resolve as alt


def graphs(k, l, u, v):
    return {
        "sources": {"a": [k + 2, [[0, k]]], "b": [l + 2, [[1, l]]]},
        "floating": ["p", "q"],
        "diagonal": [k + u + 3, l + v + 3],
        "direct": [[0, 1, 2]],
        "mutual": [[0, 1, 3]],
    }


def exact_inputs(first, second, x):
    terms, _ = e.generate([first, second], [Network(first), Network(second)])

    def score(p):
        return sum(c * x[i] * x[j] for (i, j), c in p.items())

    delta = sum(score(v[0]) for v in terms.values())
    support = sum(abs(score(v[0])) for v in terms.values())
    return delta, support, *(sum(score(v[k]) for v in terms.values()) for k in (1, 2))


class Algebra(unittest.TestCase):
    def test_unreduced_and_polynomial_agree(self):
        a, b = graphs(4, 7, 2, 5), graphs(5, 6, 1, 0)
        branches = list(map(alt.expand, (a, b)))
        for x in itertools.product([-1, 0, 1], repeat=2):
            one, two = [alt.energy(side, x) for side in branches]
            total = [sum(r.values()) for r in (one, two)]
            D = sum(abs(one.get(k, 0) - two.get(k, 0)) for k in set(one) | set(two))
            fixed = 2 * (x[0] - x[1]) ** 2
            self.assertEqual(
                exact_inputs(a, b, x),
                (total[0] - total[1], D, total[0] - fixed, total[1] - fixed),
            )

    def test_discrete_box(self):
        # Each matched key independently takes -1/4, 0 or +1/4.
        a, b = graphs(5, 2, 2, 0), graphs(9, 4, 3, 0)
        x = (1, -1)
        delta, D, t1, t2 = exact_inputs(a, b, x)
        self.assertLess(delta, 0)
        r = Q(1, 4)
        edges = list(map(alt.expand, (a, b)))
        keys = sorted(set().union(*edges))
        before = [alt.energy(net, x) for net in edges]
        support = [alt.label(before[0][k] - before[1][k]) for k in keys]
        low = -delta - r * D - r * r * t2 / (1 - r)
        hi = -delta - r * D + r * r * t1 / (1 - r)
        possible = []
        witness = None
        for trial in itertools.product((-1, 0, 1), repeat=len(keys)):
            v = []
            for net in edges:
                changed = {
                    k: net[k] * (4 + u) for k, u in zip(keys, trial, strict=True)
                }
                v.append(sum(alt.energy(changed, x, 4).values()))
            margin = v[1] - v[0]
            possible.append(margin)
            if list(trial) == support:
                witness = margin
            if len(set(trial)) == 1:
                self.assertEqual(margin, (-delta) * (4 + trial[0]) / 4)
        self.assertEqual(len(possible), 243)
        self.assertLessEqual(low, min(possible))
        self.assertLessEqual(min(possible), witness)
        self.assertLessEqual(witness, hi)

    def test_exact_cancellation(self):
        g = graphs(3, 4, 7, 5)
        result, meta = e.generate([g, g], [Network(g), Network(g)])
        self.assertFalse(result)
        self.assertEqual(meta["cancelled_components"], 1)

    def test_identifiers(self):
        a, b = graphs(3, 5, 6, 4), graphs(3, 5, 6, 4)
        b["floating"].reverse()
        self.assertRaises(ValueError, e.generate, [a, b], [Network(a), Network(b)])

    def test_zero_margin_is_not_certified(self):
        self.assertRaises(ValueError, decision.bounds, (0, 2, 0, 2, 0, 1, 0, 1), 100)
        self.assertRaises(ValueError, decision.bounds, (1, 2, 0, 2, 0, 1, 0, 1), 10**9)
        self.assertEqual(decision.independent(((1, 1), (3, 3)), 500000000), "open")

    def test_cancellation_over_a_workload(self):
        # Two different gradient histories reverse by input. One fixed
        # perturbation cannot independently realize the two support maxima.
        rows = [(2, 2, 8, 8, 1, 1, 1, 1), (1, 1, 5, 5, 1, 1, 1, 1)]
        buf = b"".join(e.OUT.pack(*r) for r in rows) * 32768
        # Per-word signed contributions to keys 1 and 2 are (5,-3),(-2,3).
        buf += b"".join(
            k.to_bytes(16, "little", signed=True) for k in (98304, 98304, 0, 0)
        )
        totals, summed = decision.distribution(buf, 2)
        self.assertEqual(totals[:4], [98304] * 4)
        self.assertEqual(summed, 13 * 32768)
        self.assertRaises(ValueError, decision.distribution, buf + b"x", 2)


class Executable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path("build/toggles/shared-controls")
        root.mkdir(exist_ok=True, parents=True)
        cls.exe = compute.executable(Path(tempfile.mkdtemp(dir=root)))
        a, b = graphs(5, 2, 2, 0), graphs(9, 4, 3, 0)
        terms, stats = e.generate([a, b], [Network(a), Network(b)])
        cls.meta, cls.stream = e.pack(terms, stats, {"a": (0, 1), "b": (1, 0)})

    def test_negative_cross_terms_and_endian(self):
        raw = subprocess.check_output([self.exe], input=self.stream)
        self.assertEqual(len(raw), 65536 * 64 + 32 * self.meta["keys"])
        values = exact_inputs(graphs(5, 2, 2, 0), graphs(9, 4, 3, 0), (1, -1))
        actual = e.OUT.unpack_from(raw)
        for k, q in enumerate(values):
            self.assertLessEqual(actual[2 * k], e.UNIT * q)
            self.assertGreaterEqual(actual[2 * k + 1], e.UNIT * q)
        self.assertEqual(e.OUT.unpack_from(raw, 64), (0,) * 8)
        for p in (1, 10**7):
            lo, hi = decision.bounds(actual, p)
            q = alt.recompute(
                [alt.expand(graphs(5, 2, 2, 0)), alt.expand(graphs(9, 4, 3, 0))],
                (1, -1),
                actual,
                p,
                "stable",
            )
            self.assertGreater(lo, 0)
            self.assertLessEqual(lo, hi)
            self.assertEqual(q["nominal_winner"], "west")

    def test_reject_bad_packet(self):
        invalid = struct.pack("<II", 1, 1) + bytes(16384) + struct.pack("<I", 1)
        variants = (
            self.stream[:-1],
            self.stream + b"x",
            invalid + e.TERM.pack(0, 0, 1, 0, 0, 0, 0, 0),
            invalid + e.TERM.pack(0, 0, -(2**63), -(2**63), 0, 0, 0, 0),
        )
        for payload in variants:
            result = subprocess.run(
                [self.exe], input=payload, capture_output=True, check=False
            )
            self.assertEqual(result.returncode, 2)
            self.assertFalse(result.stdout)


if __name__ == "__main__":
    unittest.main()
