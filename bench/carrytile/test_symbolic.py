"""Look for false passes in the symbolic proof and independent pulse injections."""

import unittest
from unittest.mock import patch

from asic.carrytile import delivery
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


class GateMutations(unittest.TestCase):
    def test_mutants(self):
        # The checkout must contain the pinned gate tree and verified library.
        sym.verify()
        net = sym.Network(delivery.gates("carrytile").decode("ascii"))
        net.structure()
        proof = sym.Protocol(net)
        pre = proof.preload()
        short = proof.pulse(pre, 193, sym.bits(173))
        done = proof.pulse(short, 193, sym.bits(173))
        # Only mutate a private, in-memory graph. Restore the cell after each test.
        for index, before, cmd, data, expected, label in (
            (122, short, 193, 173, done, "token"),
            (130, done, 193, 173, proof.pulse(done, 193, sym.bits(173)), "extra count"),
            (140, short, 193, 173, done, "done"),
            (141, short, 0, 0, proof.pulse(short, 0, sym.bits(0)), "invalid"),
        ):
            pins = net.cells[net.bybit[index]][2]
            with self.subTest(index=index):
                with patch.dict(pins, {"D": "1'h0"}):
                    result = proof.pulse(before, cmd, sym.bits(data))
                    with self.assertRaisesRegex(ValueError, "counterexample"):
                        proof.compare(result, expected, label)
                proof.compare(proof.pulse(before, cmd, sym.bits(data)), expected, label)


if __name__ == "__main__":
    unittest.main()
