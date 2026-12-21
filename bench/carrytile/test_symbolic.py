"""Look for false passes in the symbolic proof and independent pulse injections."""

import unittest

from benchmark.trace.bitproof import Diagram

from . import edges
from . import symbolic as sym


class Counting(unittest.TestCase):
    def test_projection(self):
        d = Diagram()
        # Scattered identifiers stress skipped variables and consecutive branches.
        low, high = d.node(sym.START + 2), d.node(sym.LIMIT - 1)
        gate = d.gate("^", low, high)
        self.assertEqual(sym.cardinality(d, gate), 1 << 66)
        self.assertEqual(sym.cardinality(d, d.gate("&", low, high)), 1 << 65)
        for j in (0, sym.CLOCK, sym.OLD):
            with self.assertRaises(ValueError):
                sym.cardinality(d, d.node(j))
        for addr in range(27):
            roots = [d.node(k) for k in range(5)]
            self.assertEqual(sym.project(d, roots, addr), sym.bits(addr, 5))
            folded = d.gate("&", d.gate("^", roots[0], roots[4]), gate)
            self.assertEqual(
                sym.project(d, [folded], addr),
                [gate if (addr & 1) ^ (addr >> 4) else 0],
            )

    def test_oracle(self):
        _, count, length, rows = edges.program()
        self.assertEqual(len(rows), 688)
        self.assertGreater(count, 0)
        stream = b"".join(b for _, _, b in rows)
        self.assertEqual(len(stream), length)
        self.assertEqual(edges.validate(stream, rows), 8)
        for j in (0, 53, 54, 107, 108 * 24 + 63, length - 1):
            wrong = bytearray(stream)
            wrong[j] ^= 0x01
            with self.assertRaisesRegex(ValueError, "pulse mismatch"):
                edges.validate(bytes(wrong), rows)
        with self.assertRaises(ValueError):
            edges.validate(stream[:-108], rows)


if __name__ == "__main__":
    unittest.main()
