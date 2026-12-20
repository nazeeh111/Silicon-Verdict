"""Check assignment loss, prediction type, bounds and raw-data corruption."""

import json
import unittest

from . import check, crosscheck, diagnosis, storage, transport
from .check import MODES


class Digits(unittest.TestCase):
    def test_alternate_pattern_indices(self):
        left = bytearray([0]) * 65536
        right = left.copy()
        changed = [0, 3, 7, 8, 225, 256, 9024, 65534, 65535]
        for j, i in enumerate(changed):
            right[i] = 1 << (j % 8)
        self.assertEqual(diagnosis.different(left, right), sum(1 << x for x in changed))
        self.assertEqual(
            crosscheck.mask(left, right), sum(1 << (8 * x) for x in changed)
        )

    def test_cover_inclusion_and_greedy_loss(self):
        # Input 0 wins the popularity vote. Inputs 1 and 2 are forced.
        weights = {3: 2, 5: 2, 2: 1, 4: 1}
        got = diagnosis.optimize(weights)
        self.assertEqual(got["inputs"], [1, 2])
        self.assertEqual([s["input"] for s in got["greedy"]], [0, 1, 2])
        self.assertEqual(got["prefix"], 3)
        with self.assertRaises(ValueError):
            diagnosis.optimize({**weights, 0: 2})

    def test_sample_input_and_bit_order(self):
        raw = (storage.ROOT / "columns.bin.gz").read_bytes()
        for bad in (raw[:10], raw[:-1], raw + raw, raw + b" "):
            with self.assertRaises(ValueError):
                storage.restore(bad)
        cols, plans, _ = storage.open_store()
        for mode in MODES:
            known = storage.expand(cols, plans[mode][0])
            for i in (0, 1, 6, 19, 30, 47, 1000, 25578, 65535):
                a = i % 256
                q = i // 256
                target = (a * 21 + 25 * q) % 256
                self.assertEqual(
                    known[i * 10 : (i + 1) * 10], bytes([target] * 8 + [a, 255 - a])
                )
            with self.assertRaises(ValueError):
                storage.expand(cols, [0] * 9 + [True])

    def test_bound_witness_and_ties(self):
        doc = json.loads((storage.ROOT / "selection.json").read_bytes())
        self.assertEqual(doc["objectives"]["diagnose"]["inputs"], [19, 30, 47])
        self.assertEqual(doc["objectives"]["detect"]["inputs"], [6])
        for mode, count in zip(MODES, (33, 31), strict=True):
            self.assertEqual(len(doc["classes"][mode]), count)
        masks = [
            {x for x in range(64) if x % p in r}
            for p, r in (
                (64, {28, 29, 30, 31, 52, 53, 54, 55}),
                (32, {4, 5, 14, 15, 16, 17, 26, 27}),
                (32, {6, 7, 12, 13, 18, 19, 24, 25}),
            )
        ]
        self.assertEqual(len(set.union(*masks)), sum(map(len, masks)))
        self.assertTrue(all(len(s & {19, 30, 47}) == 1 for s in masks))

    def test_protocol_status(self):
        for mode in MODES:
            baseline = check.history(mode, transport.TRIALS)[2]
            self.assertEqual(len(baseline), 1184)
            self.assertTrue(
                all(r["matches"] for r in transport.inspect(mode, 0, baseline))
            )
            for offset in (0, 19, 36, 155, 1183):
                b = bytearray(baseline)
                b[offset] ^= 1
                with self.assertRaises(ValueError):
                    transport.inspect(mode, 0, bytes(b))
            # Preserve the CRC but corrupt the bank counter at a capture.
            # A good projection must never make that capture eligible.
            n = 7 * 37 + 8
            f = bytearray(baseline[n : n + 28])
            readout = bytes.fromhex(transport.freeze(mode)["results"][1][0])
            f[12], f[17] = readout[-2:]
            f[18:26] = readout[:8]
            f[27] ^= 1
            changed = baseline[:n] + check.crc(f) + baseline[n + 29 :]
            row = transport.inspect(mode, 1, changed)[0]
            self.assertTrue(
                row["matches"] and row["counter_reject"] and row["control_reject"]
            )
            with self.assertRaises(ValueError):
                transport.inspect(mode, 0, changed)
            with self.assertRaises(ValueError):
                transport.inspect(mode, 0, baseline[:-1])


if __name__ == "__main__":
    unittest.main()
