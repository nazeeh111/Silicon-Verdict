"""Small exhaustive partitions plus counterexamples on real endpoint records."""

import gzip
import itertools
import json
import unittest

from benchmark.product.truth import INPUTS, MASK, product

from . import coverage, pairs


class Counts(unittest.TestCase):
    def test_partitions(self):
        for left, right, a, b in itertools.product(range(16), repeat=4):
            expected = [
                (u, v)
                for u, v in itertools.product(range(4), repeat=2)
                if (left >> u) & (right >> v) & 1
                and all(((z >> u) ^ (z >> v)) & 1 == 0 for z in (a, b))
            ]
            self.assertEqual(
                pairs.common(left, right, [a, b, b, 15 ^ a]),
                (len(expected), min(expected) if expected else None),
            )

    def test_whole_space(self):
        self.assertEqual(pairs.common(MASK, MASK, []), (1 << 32, (0, 0)))
        self.assertEqual(
            pairs.common(INPUTS[0], MASK ^ INPUTS[0], [INPUTS[0]]), (0, None)
        )
        for bit in range(16):
            self.assertEqual(pairs.flip(INPUTS[bit], bit), MASK ^ INPUTS[bit])
            self.assertEqual(
                pairs.flip(INPUTS[(bit + 3) % 16], bit), INPUTS[(bit + 3) % 16]
            )

    def test_controls(self):
        for u in range(65536):
            v = ((u * 513) ^ 0x436B) & 0xFFFF
            case = pairs.answer(u, v)
            self.assertEqual(product(u) ^ case["mask"], v)
            self.assertEqual(product(v) ^ case["mask"], case["q2"])
            self.assertEqual(case["q2"] ^ v, product(v) ^ product(u))

    def test_tamper(self):
        data = json.loads(
            gzip.decompress((coverage.OUTPUT / "mapped-paths.json.gz").read_bytes())
        )
        self.assertEqual(len(coverage.decode(data)), 352)
        target = next(
            p
            for p in data["proofs"][0]["tests"]
            if p["counts"]["programmable"]["equal"]["witness"]
        )
        target["counts"]["programmable"]["equal"]["witness"]["mask"] ^= 128
        with self.assertRaisesRegex(ValueError, "count"):
            coverage.decode(data)

    def test_distinct_initial(self):
        self.assertEqual(
            pairs.answer(0x01FF, 0x0100), {"u": 511, "v": 256, "mask": 511, "q2": 511}
        )
        self.assertRaises(ValueError, pairs.answer, -1, 0)
        self.assertRaises(ValueError, pairs.answer, 0, 65536)


if __name__ == "__main__":
    unittest.main()
