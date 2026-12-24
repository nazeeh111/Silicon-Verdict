"""Adversarial edits to scan values, metadata, failure reports and public pins."""

import unittest
from copy import deepcopy

from manufacturing.records import digest

from . import records, scan


class Relocation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = records.load()
        cls.raw = records.expected_streams()["preload.bin"]

    def test_ledger(self):
        self.assertEqual(
            records.validate(self.panel),
            {"layouts": 6, "transactions": 14256, "scans": 57024, "bytes": 1539648},
        )

    def test_mutated_copy(self):
        for fault in (
            "address",
            "model",
            "pin",
            "trials",
            "class",
            "source",
            "control",
            "reason",
            "hash",
            "assembly",
        ):
            d = deepcopy(self.panel)
            if fault == "address":
                d["assembly"]["cases"][0]["address"] = 417
            if fault == "model":
                del d["receipts"]["cells"]
            if fault == "pin":
                d["receipts"]["routed"]["pin"]["commit"] = "d" * 40
            if fault == "trials":
                del d["phases"]["reference"]["3"]
            if fault == "class":
                d["assembly"]["assigned"] = True
            if fault == "source":
                d["receipts"]["cells"]["manifest"]["head_sha"] = "c" * 40
            if fault == "control":
                d["phases"]["relocated"]["2"]["exit"] = 0
            if fault == "reason":
                log = d["phases"]["relocated"]["1"]
                log["lines"][0] = log["lines"][0].replace("421", "418")
                log["sha256"] = digest(("\n".join(log["lines"]) + "\n").encode())
            if fault == "hash":
                d["phases"]["reference"]["0"]["sha256"] = "f" * 64
            if fault == "assembly":
                d["assembly"]["cases"][1]["methods"].reverse()
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                records.validate(d)

    def test_raw_size_order_and_endpoints(self):
        for wrong in (
            self.raw[:-1],
            self.raw + b"0",
            self.raw[:108][::-1] + self.raw[108:],
        ):
            with self.assertRaises(ValueError):
                scan.validate(wrong)
        # Flip the same bit on both scans to defeat a simple mirror comparison.
        table = scan.tables()
        for pos in (0, 253, 261, 792, 1584 + 253, 1584 + 261, 2375):
            _, n, a, q = table[pos]
            good = self.raw[pos * 108 : pos * 108 + 108]
            scan.decode(good, n, a, q)
            for offset in (0, 54):
                for column in range(27):
                    changed = bytearray(good)
                    changed[offset + column] ^= 1
                    changed[offset + 53 - column] ^= 1
                    with (
                        self.subTest(pos=pos, offset=offset, column=column),
                        self.assertRaises(ValueError),
                    ):
                        scan.decode(changed, n, a, q)

    def test_corrupt_last_bank(self):
        last = self.raw[:-1] + bytes([self.raw[-1] ^ 128])
        with self.assertRaisesRegex(ValueError, "address 736 applied case 791"):
            scan.validate(last)


if __name__ == "__main__":
    unittest.main()
