"""Cross-check the blocking requirement on actual IHP compound cells."""

import itertools
import unittest

from characterization.library import verify

from . import masking as m


class Masking(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        verify()

    def test_unstable(self):
        d = m.path.Space()
        free = m.sy.Level(0, 1, 0)
        zero = m.sy.Level(0, 0, 1)
        one = m.sy.Level(1, 1, 1)
        bad = m.rejected("sg13cmos5l_a21oi_1", "Y", "B1", ("A1", "A2"), 0, 1)
        self.assertEqual(bad, ((1, 1),))
        self.assertEqual(m.accept(d, [free, zero], bad), 1)
        self.assertEqual(m.accept(d, [free, one], bad), 0)
        self.assertEqual(m.accept(d, [zero, free], bad), 1)
        self.assertEqual(m.accept(d, [free, free], bad), 0)
        self.assertEqual(m.accept(d, [m.sy.Level(0, 0, 0), one], bad), 0)
        inv = m.rejected("sg13cmos5l_a21oi_1", "Y", "B1", ("A1", "A2"), 1, 1)
        self.assertEqual(m.accept(d, [zero, zero], inv), 0)
        other = m.rejected("sg13cmos5l_o21ai_1", "Y", "B1", ("A1", "A2"), 1, 0)
        self.assertEqual(other, ((0, 0),))
        self.assertEqual(m.accept(d, [free, one], other), 1)
        self.assertEqual(m.accept(d, [free, zero], other), 0)

    def test_scalar_formula(self):
        d = m.path.Space()
        for typ, fn in (
            ("a21oi", lambda a, b, c: 1 - ((a & b) | c)),
            ("o21ai", lambda a, b, c: 1 - ((a | b) & c)),
        ):
            pins = ["A1", "A2", "B1"]
            for i in range(3):
                others = [k for k in pins if k != pins[i]]
                for x, y in itertools.product(range(2), repeat=2):
                    reject = m.rejected(
                        "sg13cmos5l_" + typ + "_1", "Y", pins[i], tuple(others), x, y
                    )
                    for p, q in itertools.product((0, 1, None), repeat=2):
                        legal = 1
                        for a, b in itertools.product(range(2), repeat=2):
                            if p is not None and a != p or q is not None and b != q:
                                continue
                            for j in (0, 1):
                                args = [a, b]
                                args.insert(i, x ^ j)
                                legal &= int(fn(*args) == (y ^ j))
                        levels = [
                            m.sy.Level(t or 0, t or 0, int(t is not None))
                            for t in (p, q)
                        ]
                        self.assertEqual(m.accept(d, levels, reject), legal)

    def test_conditional(self):
        d = m.path.Space()
        a = d.a[31]
        state = m.sy.Level(a, a, 1)
        free = m.sy.Level(0, 1, 0)
        true = m.accept(d, [free, state], ((1, 1),))
        self.assertEqual(true, d.neg(a))
        self.assertEqual(d.count(true), 1 << 63)
