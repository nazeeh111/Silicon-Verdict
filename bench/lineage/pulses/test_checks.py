"""Fail closed on duplicate or unsupported delay checks, even if counts still agree."""

import unittest
from types import SimpleNamespace

from ..period.search import DelayTables

CELL = SimpleNamespace(kind={"r": "flipflop"}, out={"r": "Q"})
BASE = """(TIMESCALE 1ns)
(DIVIDER .)
 (CELL
 (CELLTYPE "flipflop")
 (INSTANCE r)
 (TIMINGCHECK
   (SETUP (posedge D) (posedge CLK) (0.070:0.121:0.140))
   (SETUP (negedge D) (posedge CLK) (0.060:0.111:0.135))
   (WIDTH (posedge CLK) (0.130:0.131:0.135))
   (WIDTH (negedge CLK) (0.110:0.120:0.130))
   (WIDTH (negedge RESET_B) (0.000:0.000:0.000))
 )
 )"""


def parse(raw):
    table = DelayTables.__new__(DelayTables)
    table.read_tables(raw, CELL, (0, 0, 2, 2))
    return table


class DelayRecords(unittest.TestCase):
    def test_separate_edges(self):
        t = parse(BASE)
        self.assertEqual(t.setup, {("r", 0): (70, 140), ("r", 1): (60, 135)})
        self.assertEqual(t.width, {("r", 0): (130, 135), ("r", 1): (110, 130)})

    def test_duplicate_even_when_different_order(self):
        for name in ("(SETUP (posedge", "(WIDTH (posedge", "(WIDTH (negedge RESET"):
            (old,) = [s for s in BASE.splitlines() if name in s]
            new = old.replace("0.140", "0.090").replace("0.130", "0.070")
            for a, b in ((old, new), (new, old)):
                with (
                    self.subTest(rule=name),
                    self.assertRaisesRegex(ValueError, "duplicate"),
                ):
                    parse(BASE.replace(old, a + "\n" + b))

    def test_do_not_mix_conditionals(self):
        for other in [
            "(SETUPHOLD D CLK (0.001) (0.002))",
            "(WIDTH CLK (0.100))",
            "(COND A (SETUP (posedge D) (posedge CLK) (0.070:0.121:0.140)))",
        ]:
            with self.assertRaisesRegex(ValueError, "unsupported"):
                parse(BASE.replace("(TIMINGCHECK", "(TIMINGCHECK\n" + other))
        with self.assertRaises(ValueError):
            parse(BASE.replace("posedge D", "negedge D"))


if __name__ == "__main__":
    unittest.main()
