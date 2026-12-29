"""Scale the same physical capacitances with varied spellings and precision."""

import unittest
from decimal import Decimal, localcontext

from . import extract


class ExactCapacitance(unittest.TestCase):
    def test_no_rounding_before_comparison(self):
        tiny = "1." + "0" * 27 + "1"
        caps = {
            "bare": ({}, {tiny + "f": 1, "-1f": 1}),
            "filler": ({}, {"1f": 1, "-1f": 1}),
        }
        with localcontext() as ctx:
            ctx.prec = 8
            self.assertEqual(extract.femto(tiny + "f"), Decimal(tiny))
            actual = extract.quantify(caps)
            self.assertEqual(ctx.prec, 8)
        self.assertEqual(Decimal(actual["bare"]["sum_fF"]), Decimal("1e-28"))
        self.assertFalse(actual["filler"]["equal"])
        self.assertEqual(actual["filler"]["added"], 1)
        self.assertEqual(actual["filler"]["removed"], 1)

    def test_sum_independent_of_count_order_and_context(self):
        items = [("0.01p", 123456789), ("1a", 3), ("-10f", 123456789)]
        for seq in (items, items[::-1]):
            with localcontext() as ctx:
                ctx.prec = 5
                case = {"bare": ({}, dict(seq))}
                self.assertEqual(
                    Decimal(extract.quantify(case)["bare"]["sum_fF"]), Decimal("0.003")
                )

    def test_empty_and_zero(self):
        case = {"bare": ({}, {}), "fill": ({}, {"0f": 10})}
        actual = extract.quantify(case)
        self.assertEqual(actual["bare"]["sum_fF"], "0")
        self.assertEqual(actual["fill"]["nonzero"], 0)
        self.assertEqual(actual["fill"]["added"], 10)
