"""Tests of the mixed issue and of deliberately altered interpretations."""

import unittest

from . import design, formal, partitions, timing, transfer


class Mixed(unittest.TestCase):
    def test_issued(self):
        design.check()
        cases = transfer.cases()
        self.assertEqual(len(cases), 9)
        self.assertEqual(cases["target"]["product"], [44474, 44475, 44630])
        self.assertEqual(cases["target"]["filter"], [110, 46, 238])
        for mode in design.MODES:
            source = design.project(mode)
            self.assertEqual(design.rtl(mode), source["src/project.v"])
            self.assertEqual(source["test/tb.sv"].count(b"trial(16'd"), 9)
            self.assertEqual(design.rtl(mode).count(b"multiply_proposed bank"), 2)
            self.assertEqual(design.rtl(mode).count(b"sv_k37x45_signed lane_"), 2)
        self.assertEqual(transfer.organize("mixed", "product"), [[0, 3], [1, 2]])
        self.assertEqual(transfer.organize("swapped", "filter"), [[5, 6], [4, 7]])

    def test_register_alias(self):
        for i in range(16):
            self.assertEqual(formal.canonical(f"mask[{i}]"), f"q{12 + i // 8}[{i % 8}]")
            self.assertEqual(
                formal.canonical(f"bank3.u[{i}]"), f"q{6 + i // 8}[{i % 8}]"
            )
        self.assertEqual(formal.canonical("lane_11.b[4]"), "q11[4]")
        self.assertEqual(formal.canonical("lane_15.b[4]"), "lane_15.b[4]")
        self.assertRaisesRegex(
            ValueError, "register count", formal.registers, "module bad; endmodule"
        )

    def test_clocks(self):
        self.assertTrue(timing.permitted(15, 0, "data"))
        self.assertFalse(timing.permitted(15, 16, "data"))
        self.assertFalse(timing.permitted(71, 72, "reg"))
        self.assertTrue(timing.permitted(111, 63, "mask"))
        self.assertFalse(timing.permitted(111, 95, "mask"))
        self.assertTrue(timing.permitted(120, 122, "held"))
        self.assertFalse(timing.permitted(120, 114, "held"))
        self.assertFalse(timing.permitted(32, 32, "mask"))

    def test_control_threshold(self):
        c = transfer.comparison([[150000, 151000], [210000, 211000]], 100000, 0)
        self.assertFalse(c["clear_all"] or c["clear_paired"])
        self.assertTrue(c["agrees"])
        r = transfer.comparison([[150001, 165000], [202000, 218000]], 100000, 0)
        self.assertTrue(r["clear_paired"])
        self.assertFalse(r["clear_all"])
        r = transfer.comparison([[200000, 150001], [151000, 180000]], 80000, 0)
        self.assertFalse(r["agrees"] or r["clear_paired"])
        self.assertEqual(r["excess_fs"], 20000)
        r = transfer.comparison([[200000, 150001], [151000, 200000]], 80000, 1)
        self.assertIsNone(r["winner"])
        self.assertEqual(r["excess_fs"], 0)

    def test_partition(self):
        for i in range(4):
            name = f"word{i}"
            calls = partitions.queries(name)
            self.assertEqual(len(set(calls)), 16)
            for n, q in enumerate(calls):
                self.assertIn(f"prior[{16 * i + 7}:{16 * i + 4}] 4'd{n} ", q)
        self.assertRaises(ValueError, partitions.validate, "word0", partitions.DONE)
        self.assertRaises(ValueError, partitions.validate, "controller", partitions.BAD)

    def test_empty(self):
        self.assertRaisesRegex(
            ValueError, "case inventory", transfer.requests, {"tests": {}}
        )
        self.assertRaises(ValueError, transfer.comparison, [[1, 2], [3, None]], 12, 0)
