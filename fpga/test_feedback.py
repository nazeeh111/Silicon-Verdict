import unittest
import json

import accumulator as unit
from feedback_audit import IMAGES, audit_frames, verify
from demo import framed


def encode(rows):
    return b"".join(json.dumps(r).encode() + b"\n" for r in rows)


class Feedback(unittest.TestCase):
    def setUp(self):
        self.original = (unit.SNAP / "frames.jsonl").read_bytes()
        self.rows = [
            dict(
                json.loads(r),
                evidence="declared_fpga_serial",
                device_id="toy",
                image_sha256=IMAGES["linux-x64"],
            )
            for r in self.original.splitlines()
        ]

    def test_simulation(self):
        self.assertEqual(verify()["checked_frames"], 26)
        with self.assertRaises(ValueError):
            audit_frames(self.original, "toy")
        self.assertFalse(audit_frames(encode(self.rows), "toy")["board_authenticated"])

    def test_identity(self):
        for rows in (
            self.rows[1:],
            self.rows + [self.rows[0]],
            list(reversed(self.rows)),
        ):
            with self.assertRaises(ValueError):
                audit_frames(encode(rows), "toy")
        for raw in (
            encode(self.rows)[:-1],
            encode(self.rows).replace(b"{", b'{"device_id":"toy",', 1),
        ):
            with self.assertRaises(ValueError):
                audit_frames(raw, "toy")
        with self.assertRaises(ValueError):
            audit_frames(encode(self.rows), "wrong")

    def test_corrupt_with_valid_crc(self):
        for index, row in enumerate(self.rows):
            for lane in range(16):
                raw = bytearray.fromhex(row["reply_hex"])[:-1]
                raw[7 + lane] ^= 1
                edited = self.rows.copy()
                edited[index] = dict(row, reply_hex=framed(raw).hex())
                with (
                    self.subTest(index=index, lane=lane),
                    self.assertRaisesRegex(ValueError, "invalid state"),
                ):
                    audit_frames(encode(edited), "toy")


if __name__ == "__main__":
    unittest.main()
