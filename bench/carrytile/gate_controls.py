"""Run the four routed gate mutations after loading the pinned cell library.

The general bench discovery suite runs offline. The library-backed checkout
job fetches this netlist by commit and must run these controls explicitly.
"""

import unittest
from unittest.mock import patch

from asic.carrytile import delivery

from . import symbolic as sym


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
