"""Fail closed on altered process records, substituted layouts and false matches."""

import lzma
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from . import device as d
from . import survey


class Process(unittest.TestCase):
    def test_lossless_and_framed(self):
        content = {k: (k + "\n").encode() for k in d.NAMES}
        packet = d.compress(content)
        self.assertEqual(d.recover(packet), content)
        for changed in (packet[:-1], packet + b"\0", packet + packet):
            with self.assertRaises((ValueError, lzma.LZMAError)):
                d.recover(changed)
        with self.assertRaisesRegex(ValueError, "member bound"):
            d.recover(lzma.compress(struct.pack(">I", d.MAX + 1) + b"\0"))

    def test_replaced_receipt_and_archive(self):
        m = "carrytile-f8"
        with TemporaryDirectory() as temp:
            base = Path(temp)
            receipt = base / (m + ".json")
            raw = (d.HOME / receipt.name).read_bytes()
            receipt.write_bytes(raw + b" ")
            with self.assertRaisesRegex(ValueError, "receipt"):
                d.headers(m, base)
            receipt.write_bytes(raw)
            (base / (m + ".xz")).write_bytes(b"other stream")
            with self.assertRaisesRegex(ValueError, "packet"):
                d.headers(m, base)

    def test_process_table(self):
        self.assertIn(survey.make(), survey.OUTPUT.read_text())
        m = "carryfliptile-f8"
        doc, sel = d.headers(m)
        with self.assertRaisesRegex(ValueError, "identity"):
            survey.audit("carrytile-f8", doc, sel)
        doc["layouts"]["bare"]["devices"]["width"]["match"] = True
        with self.assertRaisesRegex(ValueError, "device comparisons"):
            survey.audit(m, doc, sel)

    def test_hidden_density_violation(self):
        m = "carryfliptile-f32"
        doc, sel = d.headers(m)
        result = survey.audit(m, doc, sel)
        self.assertEqual(result[3], "-1.909515")
        row = doc["layouts"]["filler"]["drc"]
        row["violations"] = {}
        row["markers"] = 0
        with self.assertRaisesRegex(ValueError, "rule outcomes"):
            survey.audit(m, doc, sel)
