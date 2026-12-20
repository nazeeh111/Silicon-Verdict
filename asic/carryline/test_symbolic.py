"""Independent small-space checks for path witnesses and uncertainty accounting."""

import itertools
import unittest

from asic.offset.excite import interval

from . import stage
from .symbolic import COMPLEMENT, TOTAL, Level, Logic, Space, interleave, pair


class Exact(unittest.TestCase):
    def test_count(self):
        d = Space()
        self.assertEqual(d.count(d.a[-1]), 1 << 63)
        self.assertEqual(d.count(d.both(d.a[13], d.b[0], d.a[31])), 1 << 61)
        self.assertEqual(d.count(d.complement), COMPLEMENT)
        self.assertEqual(d.count(d.both(d.complement, d.a[5], d.b[5])), 0)
        self.assertEqual(d.count(d.both(d.complement, d.a[31])), 1 << 31)
        for bit, y in enumerate(d.sums(0)):
            change = d.gate("^", y, d.sums(1)[bit])
            self.assertEqual(d.count(change), TOTAL >> bit)
            self.assertEqual(d.describe(change)["complement"], COMPLEMENT)
        self.assertEqual(int(d.describe(change)["count"]), 1 << 33)
        self.assertEqual(d.describe(change)["reference"], 0)

    def test_panel(self):
        d = Space()
        for sample, (a, b) in enumerate(stage.stimuli()):
            n = interleave(a, b)
            self.assertEqual(pair(n), [a, b])
            self.assertEqual(n, d.samples[sample])
            for ci in (0, 1):
                y = sum(d.evaluate(t, n) << k for k, t in enumerate(d.sums(ci)))
                self.assertEqual(y, (a + b + ci) % COMPLEMENT)
        alt = d.describe(d.complement)
        self.assertEqual((alt["stress"], alt["reference"], alt["examples"]), (32, 0, 4))
        self.assertEqual(alt["panel_mask"], "fffffffff00000000")
        self.assertEqual(d.describe(0)["example"], None)
        self.assertTrue(int(d.describe(1)["count"]) > 2**53)
        with self.assertRaises(ValueError):
            d.summarize((1, 0, 1))

    def test_certificate(self):
        d = Space()
        x = d.a[9]
        logic = Logic(d)
        switch = Level(0, 1, 0)
        stable = Level(x, x, 1)
        self.assertEqual(logic.gate("&", switch, stable), Level(0, x, d.neg(x)))
        self.assertEqual(logic.gate("|", switch, stable), Level(x, 1, x))
        self.assertEqual(logic.gate("^", switch, stable), Level(x, d.neg(x), 0))
        self.assertEqual(logic.gate("^", switch, switch), Level(0, 0, 0))
        self.assertEqual(logic.gate("&", 0, switch), Level(0, 0, 1))

    def test_low_columns(self):
        d = Space()
        functions = [d.sums(c) for c in (0, 1)]
        for i in range(5):
            roots = d.both(functions[0][i], d.neg(functions[1][i]))
            exact = 0
            for a, b in itertools.product(range(32), repeat=2):
                yes = ((a + b) >> i) & 1 and not (((a + b + 1) >> i) & 1)
                self.assertEqual(d.evaluate(roots, interleave(a, b)), int(yes))
                exact += yes
            self.assertEqual(d.count(roots), exact << 54)

    def test_shared_delay(self):
        first = {"launch": (1, (5, 10)), "A": (1, (4, 7))}
        second = {"launch": (1, (5, 10)), "B": (1, (1, 3))}
        self.assertEqual(interval((1, first), (-1, second)), [1, 6])
        with self.assertRaises(ValueError):
            interval((1, first), (-1, {"launch": (1, (6, 10))}))
