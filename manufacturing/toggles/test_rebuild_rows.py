"""Check column order, state order, final short blocks and stream integrity."""

import gzip
import unittest
from io import BytesIO

from . import rebuild_rows as reader


class TerminalReplay(unittest.TestCase):
    def test_toy(self):
        # Before/after rows for words 0, 1 and 2. Lexical order is a then b.
        cols = {"b": (0b101, 0b010), "a": (0b011, 0b110)}
        expect = b"11\n00\n10\n11\n01\n10\n"
        for size in (1, 2, 3, 4, 2048):
            self.assertEqual(b"".join(reader.chunks(cols, 3, block=size)), expect)
        with self.assertRaises(ValueError):
            next(reader.chunks(cols, 3, block=0))

    def test_archive(self):
        for mode, size in (("four", 119275520), ("exchange4", 116129792)):
            with self.subTest(mode=mode):
                count, sha = reader.stream(mode)
                self.assertEqual(count, size)
                self.assertEqual(sha, reader.receipt(mode)["output_sha256"])

    def test_invalid(self):
        raw = gzip.decompress(reader.location("four").read_bytes())
        for bad in [raw[:-1], raw[:-1] + bytes([raw[-1] ^ 1])]:
            with self.assertRaises(ValueError):
                reader.decode("four", bad)
        with self.assertRaises(ValueError):
            reader.decode("exchange4", raw)
        with self.assertRaises(ValueError):
            reader.stream("four", read=BytesIO(b"0"))


if __name__ == "__main__":
    unittest.main()
