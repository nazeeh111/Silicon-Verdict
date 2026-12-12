# SPDX-License-Identifier: Apache-2.0
"""Host regression. Virtual UART only, with no serial board access."""
import json
import os
import pty
import select
import subprocess
import sys
import uuid
import termios
import unittest
from pathlib import Path

import demo


class SmokeTest(unittest.TestCase):
    # Broadcast 00 00 -> FF 01. An independent fixed byte string protects
    # against the encoder, decoder, and expected model drifting together.
    req = bytes.fromhex("d300100000ff0198")
    payload = bytes.fromhex("5c00100000ff01 fffe 000000000000 020202020202 fe08")

    def setUp(self):
        self.reply = demo.framed(self.payload)

    def test_vectors(self):
        self.assertEqual(demo.crc8(b"123456789"), 0xF4)
        self.assertEqual(demo.request(0, 16, [0, 0, 255, 1]), self.req)
        self.assertEqual(demo.evaluate(self.req, self.reply)["status"], "ok")
        self.assertEqual(demo.expected(2, [0, 0, 255, 2]), [0, 0, 1] + 12*[0] + [8])
        with self.assertRaises(ValueError):
            demo.request(0, 15, [0]*4)
        with self.assertRaises(ValueError):
            demo.request(0, 16, [0, 0, 0, 256])

    def test_bad_data(self):
        def status(raw):
            return demo.evaluate(self.req, raw)["status"]
        self.assertEqual(status(self.reply[:-1]), "incomplete")
        self.assertEqual(status(self.reply + b"x"), "incomplete")
        for i in range(len(self.reply)):
            damaged = bytearray(self.reply)
            damaged[i] ^= 1
            self.assertEqual(status(damaged), "bad_crc")
        for i in range(7):
            stale = bytearray(self.payload)
            stale[i] ^= 1
            self.assertEqual(status(demo.framed(stale)), "unexpected_echo")
        for i in range(16):
            inconsistent = bytearray(self.payload)
            inconsistent[i+7] ^= 1
            parsed = demo.evaluate(self.req, demo.framed(inconsistent))
            self.assertEqual(parsed["status"], "mismatch")
            self.assertEqual(parsed["mismatch_lanes"], [i])

    def test_virtual_port(self):
        # Present captured-format bytes to the unmodified CLI over a local
        # pseudo-terminal. No test capture is kept or uploaded.
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        original = termios.tcgetattr(slave)
        build = Path(__file__).resolve().parents[1] / "build/fpga"
        build.mkdir(parents=True, exist_ok=True)
        dest = build / f"virtual-test-{uuid.uuid4()}.jsonl"
        self.addCleanup(dest.unlink, missing_ok=True)
        cmd = [sys.executable, str(demo.__file__), "--image", __file__,
               "--port", os.ttyname(slave), "--out", str(dest),
               "--device-id", "VIRTUAL_ONLY", "--vector", "0", "0", "255", "1"]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            self.assertTrue(select.select([master], [], [], 10)[0])
            self.assertEqual(os.read(master, 8), self.req)
            os.write(master, self.reply[:2])
            os.write(master, self.reply[2:])
            stdout, stderr = proc.communicate(timeout=5)
            self.assertEqual(proc.returncode, 0, stderr)
            self.assertIn(b"ok", stdout)
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.communicate()
        # macOS can mark buffered input for reprocessing when returning
        # to canonical mode. PENDIN is a transient driver status bit.
        restored = termios.tcgetattr(slave)
        for attributes in (restored, original):
            attributes[3] &= ~getattr(termios, "PENDIN", 0)
        self.assertEqual(restored, original)
        raw = json.loads(dest.read_text())
        self.assertEqual(raw["reply_hex"], self.reply.hex())
        self.assertEqual(raw["status"], "ok")
        self.assertEqual(demo.check_log(dest)["verified_replies"], 1)
        before = dest.read_text()
        dest.write_text(before + before)
        with self.assertRaisesRegex(ValueError, "nonconsecutive tag"):
            demo.check_log(dest)
        simulated = dict(demo.evaluate(self.req, self.reply), evidence="fpga_simulation")
        dest.write_text(before + json.dumps(simulated))
        with self.assertRaisesRegex(ValueError, "mixed sources"):
            demo.check_log(dest)
        dest.write_text(json.dumps(dict(simulated, expected=[0]*16)))
        with self.assertRaisesRegex(ValueError, "decoded fields differ"):
            demo.check_log(dest)
        dest.write_text(before)
        fail = subprocess.run(cmd, capture_output=True, timeout=5)
        self.assertNotEqual(fail.returncode, 0)
        self.assertIn(b"refusing to overwrite", fail.stderr)

if __name__ == "__main__":
    unittest.main()
