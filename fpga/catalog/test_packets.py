"""Checks against actual simulated traces, including changed UART edges."""

import gzip
import unittest
from copy import deepcopy

import audit
import packets as p

from bench.model import digest, loads


class TestCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = loads((audit.STORE / "index.json").read_bytes())
        cls.dsp = gzip.decompress((audit.STORE / "dsp.txt.gz").read_bytes())
        cls.mask = gzip.decompress((audit.STORE / "mask.txt.gz").read_bytes())

    def test_negative_controls(self):
        for key, stream in (("base", self.dsp), ("mask", self.mask)):
            row = next(p.frames(key))
            line = stream.splitlines()[0]
            fields = line.split()
            self.assertGreater(len(fields), 120)
            changes = []
            for pos in (1, 2, 3, 22, 95, -1):
                for bit in (1, 2, 4, 8, 16):
                    altered = fields[:]
                    altered[pos] = str(int(altered[pos]) ^ bit).encode()
                    changes.append(b" ".join(altered))
            for variant in [*changes, b" ".join(fields[:-1]), b" ".join(fields[:-2])]:
                with self.subTest(key=key), self.assertRaises(ValueError):
                    p.decode_tx(variant, 0, row, key)

    def test_changed_control_timing(self):
        fields = self.dsp.splitlines()[0].split()
        # Move the acceptance flag one cycle while leaving the UART reply intact.
        data = list(map(int, fields[3:]))
        previous = 15
        for i, v in enumerate(data):
            if (v ^ previous) & 1:
                self.assertEqual(v // 16, 8283)
                fields[3 + i] = str(v + 16).encode()
                break
            previous = v % 16
        with self.assertRaises(ValueError):
            p.decode_tx(b" ".join(fields), 0, next(p.frames("base")), "base")

    def test_bitstream_identity(self):
        source = self.data["base"]["receipts"]["linux-x64"]
        addr = digest(p.commands("base"))
        audit.verify_subject("base", "linux-x64", source, self.dsp, addr)
        for k, v in [
            ("subject", "rtl"),
            ("image", "0" * 64),
            ("physical", True),
            ("trace", digest(self.mask)),
            ("evidence", "fpga_capture"),
        ]:
            row = deepcopy(source)
            row[k] = v
            with self.assertRaises(ValueError):
                audit.verify_subject("base", "linux-x64", row, self.dsp, addr)

    def test_case_count(self):
        with self.assertRaises(ValueError):
            p.read("mask", self.dsp)
        with self.assertRaises(ValueError):
            p.read("base", self.dsp.split(b"\n", 1)[-1])


if __name__ == "__main__":
    unittest.main()
