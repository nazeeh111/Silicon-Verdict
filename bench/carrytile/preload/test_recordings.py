"""The scan, observation and path readers must detect faults on the optimized panel."""

import gzip
import json
import unittest

from asic.carrytile import direct, pin_archive

from . import archive, compare, design


class Recheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mode = "carrytile"
        cls.baseline = direct.load(cls.mode)[cls.mode]
        cls.reports = pin_archive.read(cls.mode)
        cls.scans = gzip.decompress((archive.ROOT / "scans.bin.gz").read_bytes())
        cls.record = json.loads(
            gzip.decompress((archive.ROOT / "carrytile.json.gz").read_bytes())
        )
        cls.solution = design.load()

    def test_changed_bank(self):
        i = 253
        # Even a coherent corruption on both scans must fail the integer comparison.
        for address in (0, 4, 8, 16, 20, 22, 24, 25, 26):
            sample = bytearray(self.scans)
            for offset in (54 + address, 107 - address):
                sample[i * 108 + offset] ^= 1
            with self.assertRaisesRegex(ValueError, "stopped scan"):
                compare.observe(
                    self.baseline, bytes(sample), self.record, self.solution
                )
        altered = list(self.record["banks"])
        altered[i] = altered[i][:-4] + "00d4"
        with self.assertRaisesRegex(ValueError, "four-edge"):
            compare.observe(
                self.baseline,
                self.scans,
                {**self.record, "banks": altered},
                self.solution,
            )

    def test_pin_mutation(self):
        pins = list(self.record["pins"])
        changed = int(self.baseline["paths"]["tt-fall-arithmetic"][31][0], 16)
        index = 261
        original = pins[index]
        value = int(original, 16) ^ (changed & -changed)
        pins[index] = f"{value:0{len(original)}x}"
        require_observation = {**self.record, "pins": pins}
        with self.assertRaisesRegex(ValueError, "held control"):
            compare.observe(
                self.baseline, self.scans, require_observation, self.solution
            )
        changes, errors, _ = compare.paths(
            self.mode, self.baseline, require_observation, self.reports
        )
        self.assertTrue(errors)
        self.assertGreater(changes["direction_differences"], 0)

    def test_witness_order(self):
        result = json.loads((archive.ROOT / "findings.json").read_bytes())
        self.assertEqual(
            result["direct_minus_neural_fs"],
            {"31": [-818985, -67629], "32": [-571063, 247511]},
        )
        self.assertEqual(result["combined"]["paired_checks"], 228096)
        self.assertEqual(result["combined"]["pin_values_changed"], 63976)
        self.assertEqual(
            result["combined"]["strict_selected"], result["combined"]["new_strict_hits"]
        )
        for mode, summary in result["layouts"].items():
            with self.subTest(mode=mode):
                self.assertFalse(summary["discrepancies"])
                self.assertEqual(summary["counts"]["hidden_word"], 6)
                self.assertEqual(summary["counts"]["original_word_match"], 70)


if __name__ == "__main__":
    unittest.main()
