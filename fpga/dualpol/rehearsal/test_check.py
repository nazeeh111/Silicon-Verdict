"""Read the existing lab kit in memory and challenge the standalone reader."""

import unittest
import zipfile

from fpga.dualpol.rehearsal import check


class Rehearsal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = check.load()

    def test_kit(self):
        with zipfile.ZipFile("output/replication/silicon-verdict-e-series.zip") as kit:
            root = zipfile.Path(kit, "silicon-verdict-e-series/fpga/dualpol/records/")
            self.assertEqual(check.load(root), self.rows)

    def test_pairs(self):
        self.assertEqual(
            check.shortest(self.rows), [(i, j) for i in range(3) for j in (4, 5)]
        )

    def test_faults(self):
        for key, rows in self.rows.items():
            tx, rx = rows[6]
            with self.subTest(image=key):
                self.assertEqual(rx[31:38].hex(), "a4cf0000ad02e4")
                body = rx[:19] + check.predict(tx, ignore_hold=True)
                self.assertEqual(body[19:27], b"\xff" * 8)
                self.assertEqual(body[31:38].hex(), "a5cfffffad02e4")
                fake = body + bytes([check.crc(body)])
                with self.assertRaisesRegex(ValueError, "CRC valid, register 00"):
                    check.check(tx, fake)
                for bad, reason in (
                    (rx[:-1], "39 reply"),
                    (rx + b"!", "39 reply"),
                    (rows[5][1], "echo"),
                    (rx[:-1] + bytes([rx[-1] ^ 1]), "reply CRC"),
                ):
                    with self.assertRaisesRegex(ValueError, reason):
                        check.check(tx, bad)

    def test_each_register(self):
        for rows in self.rows.values():
            for tx, rx in rows.values():
                for offset, addr in enumerate((*range(8), *range(16, 27)), 19):
                    body = bytearray(rx[:-1])
                    body[offset] ^= 1
                    with self.assertRaisesRegex(
                        ValueError, f"CRC valid, register {addr:02X} "
                    ):
                        check.check(tx, bytes(body) + bytes([check.crc(body)]))
