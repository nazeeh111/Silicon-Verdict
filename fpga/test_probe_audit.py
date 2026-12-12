"""Parser controls. All input bytes come from simulation or deliberate mutations."""
import json
from pathlib import Path
import unittest

import demo
import probe
import probe_audit as audit


def stream(rows):
    return b"".join(json.dumps(r).encode() + b"\n" for r in rows)


class ProbeTest(unittest.TestCase):
    def setUp(self):
        self.sim = Path("fpga/probe-evidence/frames.jsonl").read_bytes()
        self.rows = [dict(json.loads(line), evidence="declared_fpga_serial", device_id="fixture",
                          image_sha256=audit.HOSTS[probe.SNAP][1]) for line in self.sim.splitlines()]

    def test_hosts(self):
        self.assertEqual(audit.verify(), self.rows[0]["image_sha256"])
        record = audit.declared(stream(self.rows), "fixture")
        self.assertEqual(record["checked_frames"], 12)
        self.assertFalse(record["board_authenticated"])
        self.assertFalse(record["timing_measurement"])

    def test_length_identity_and_replay(self):
        data = stream(self.rows)
        for raw in (self.sim, data[:-1], stream(self.rows[:-1]), stream(self.rows + self.rows),
                    stream(list(reversed(self.rows))), stream([self.rows[0]]*12),
                    data.replace(b"{", b'{"device_id":"fixture",', 1)):
            with self.assertRaises(ValueError):
                audit.declared(raw, "fixture")
        with self.assertRaises(ValueError):
            audit.declared(data, "unknown")
        for key in self.rows[0]:
            raw = stream([dict(self.rows[0], **{key: "wrong"})] + self.rows[1:])
            with self.assertRaises(ValueError):
                audit.declared(raw, "fixture")

    def test_syntactically_valid_reply_faults(self):
        for index, item in enumerate(self.rows):
            original = bytes.fromhex(item["reply_hex"])
            for lane in range(16):
                with self.subTest(index=index, lane=lane):
                    bad = bytearray(original[:-1])
                    bad[7+lane] ^= 1
                    rows = self.rows.copy()
                    rows[index] = dict(item, reply_hex=demo.framed(bad).hex())
                    with self.assertRaises(ValueError):
                        audit.declared(stream(rows), "fixture")


if __name__ == "__main__":
    unittest.main()
