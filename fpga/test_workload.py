# SPDX-License-Identifier: Apache-2.0
"""Fault injection and a local pseudo-terminal. Never probes a physical port."""

import io
import json
import os
import pty
import select
import subprocess
import sys
import unittest
import uuid
from contextlib import redirect_stdout
from unittest.mock import patch

import demo
import workload as w


class WorkloadTest(unittest.TestCase):
    def setUp(self):
        w.OUT.mkdir(parents=True, exist_ok=True)
        self.path = w.OUT / f"virtual-only-{uuid.uuid4().hex}.jsonl"
        self.addCleanup(self.path.unlink, missing_ok=True)
        self.rows = [json.loads(line) for line in w.RECORD.read_text().splitlines()]

    def fail_check(self, reason, source="fpga_simulation"):
        self.path.write_text("".join(json.dumps(r) + "\n" for r in self.rows))
        with self.assertRaisesRegex(ValueError, reason):
            w.verify(self.path, source)

    def test_simulated(self):
        result = io.StringIO()
        with redirect_stdout(result):
            w.verify(w.RECORD, "fpga_simulation")
        receipt = json.loads(result.getvalue())
        self.assertEqual(receipt["verified_replies"], 33)
        self.assertIs(receipt["board_authenticated"], False)
        self.assertEqual(receipt["workload"], w.SHA)
        self.fail_check("wrong medium", "fpga_uart")
        self.rows[0]["device_id"] = "invented"
        self.fail_check("board fields")

    def test_truncated(self):
        self.rows.pop()
        self.fail_check("wrong number of frames")

    def test_reordered(self):
        self.rows[2], self.rows[3] = self.rows[3], self.rows[2]
        self.fail_check("nonconsecutive tag")

    def test_valid_substitution(self):
        # A different valid pair and matching CRC/reply must still fail.
        q = demo.request(0, 16, self.rows[1]["vector"])
        a = demo.framed([0x5C, *q[1:7], *self.rows[1]["lanes"]])
        self.rows[0].update(demo.evaluate(q, a))
        self.assertEqual(self.rows[0]["status"], "ok")
        self.fail_check("wrong request")

    def test_forged_lane_with_repaired_crc(self):
        r = self.rows[10]
        a = bytearray.fromhex(r["reply_hex"])
        a[18] ^= 64
        r["reply_hex"] = demo.framed(a[:-1]).hex()
        self.fail_check("mismatch")

    def test_wrong_evidence(self):
        self.rows[5]["evidence"] = "silicon"
        self.fail_check("unknown evidence type")

    def test_changed_hashes(self):
        self.rows[-1].pop("stimulus_sha256")
        self.fail_check("evidence drift")
        self.rows[-1].update(stimulus_sha256=w.SHA, image_sha256="0" * 64)
        self.fail_check("evidence drift")
        self.path.write_bytes(w.SOURCE.read_bytes() + b" ")
        with (
            patch.object(w, "SOURCE", self.path),
            self.assertRaisesRegex(ValueError, "vectors changed"),
        ):
            w.stimuli()

    def test_extended_identity_and_wrap(self):
        rows = [json.loads(r) for r in w.EXTENDED.read_text().splitlines()]
        self.assertEqual(len(rows), 387)
        self.assertEqual(len({tuple(x["vector"]) for x in rows}), 387)
        self.assertEqual(
            [(x["request_hex"], x["reply_hex"]) for x in rows[:33]],
            [(x["request_hex"], x["reply_hex"]) for x in self.rows],
        )
        self.assertEqual([r["tag"] for r in rows[254:258]], [254, 255, 0, 1])
        self.assertEqual([r["vector"] for r in rows[-4:]], w.stimuli("extended")[-4:])
        self.assertEqual(
            w.digest(w.EXTENDED),
            "77d3e8c5c151d55e8b9c6cf86f4fef68b53b4baff5376c3e177b22f6c76714f2",
        )
        with redirect_stdout(io.StringIO()):
            w.verify(w.EXTENDED, "fpga_simulation", "extended")
        with self.assertRaisesRegex(ValueError, "wrong number of frames"):
            w.verify(w.EXTENDED, "fpga_simulation")

    def test_tag_wrap_cannot_mask_replay(self):
        rows = w.EXTENDED.read_text().splitlines()
        # Both damage patterns preserve tag continuity, CRC and arithmetic.
        self.path.write_text("\n".join(rows[256:]) + "\n")
        self.assertEqual(demo.check_log(self.path)["verified_replies"], 131)
        with self.assertRaisesRegex(ValueError, "wrong number of frames"):
            w.verify(self.path, "fpga_simulation", "extended")
        rows[0], rows[256] = rows[256], rows[0]
        self.path.write_text("\n".join(rows) + "\n")
        self.assertEqual(demo.check_log(self.path)["verified_replies"], 387)
        with self.assertRaisesRegex(ValueError, "wrong request"):
            w.verify(self.path, "fpga_simulation", "extended")

    def test_diagnostic_is_distinct_and_bound_to_proof(self):
        with redirect_stdout(io.StringIO()):
            w.verify(w.DIAGNOSTIC, "fpga_simulation", "diagnostic")
        self.assertEqual(
            w.digest(w.DIAGNOSTIC),
            "127128270f4932ee2e6b7a1f7d9d56f8c089eb710c0981b736d83b085f07c549",
        )
        small = w.stimuli("diagnostic")
        self.assertEqual(len(small), 11)
        self.assertTrue(all(x in small for x in w.stimuli("extended")[-4:]))
        raw = w.DIAGNOSTIC.read_text().splitlines()
        self.assertEqual([json.loads(x)["vector"] for x in raw], small)
        with self.assertRaisesRegex(ValueError, "wrong number of frames"):
            w.verify(w.DIAGNOSTIC, "fpga_simulation", "extended")
        # A valid 11-row prefix from another run must not pass as the diagnostic.
        self.path.write_text("\n".join(w.RECORD.read_text().splitlines()[:11]) + "\n")
        with self.assertRaisesRegex(ValueError, "wrong request|evidence drift"):
            w.verify(self.path, "fpga_simulation", "diagnostic")
        self.path.write_bytes(w.PROOF.read_bytes() + b" ")
        with (
            patch.object(w, "PROOF", self.path),
            self.assertRaisesRegex(ValueError, "diagnostic proof changed"),
        ):
            w.stimuli("diagnostic")

    def test_extended_source_drift(self):
        self.path.write_bytes(w.SUPPLEMENT.read_bytes() + b" ")
        with (
            patch.object(w, "SUPPLEMENT", self.path),
            self.assertRaisesRegex(ValueError, "sources changed"),
        ):
            w.stimuli("extended")

    def test_virtual_uart(self):
        # Feed real simulator responses back to the capture CLI in a temporary
        # directory. Virtual bytes cannot authenticate hardware or measure it.
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        cmd = [
            sys.executable,
            w.__file__,
            "--port",
            os.ttyname(slave),
            "--device-id",
            "VIRTUAL_ONLY",
            "--out",
            self.path,
        ]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            for row in self.rows:
                q = b""
                while len(q) < 8:
                    self.assertTrue(select.select([master], [], [], 120)[0])
                    q += os.read(master, 8 - len(q))
                self.assertEqual(q.hex(), row["request_hex"])
                self.assertEqual(os.write(master, bytes.fromhex(row["reply_hex"])), 24)
            stdout, stderr = proc.communicate(timeout=120)
            self.assertEqual(proc.returncode, 0, stderr)
            receipt = json.loads(stdout.splitlines()[-1])
            self.assertFalse(receipt["board_authenticated"])
            self.assertEqual(receipt["verified_replies"], len(self.rows))
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.communicate()
        self.rows = [json.loads(s) for s in self.path.read_text().splitlines()]
        self.fail_check("wrong medium")
        for row in self.rows:
            row.update(operator_image_sha256="0" * 64)
        self.fail_check("wrong operator image", "fpga_uart")


if __name__ == "__main__":
    unittest.main()
