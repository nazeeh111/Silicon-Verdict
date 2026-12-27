"""Test the actual two-lane schedules and fail closed on protocol faults."""

import io
import json
import socket
import subprocess
import sys
import tempfile
import unittest
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from firmware.carryspan import protect
from manufacturing.records import digest, formatted

from . import acquire, joint, joint_read
from . import joint_capture as capture

MODE = "carrybase"


class Transfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = capture.forecast(MODE, "loop_A", "examples")
        cls.stamp = digest(formatted(cls.plan))
        cls.pairs = [
            (bytes.fromhex(a), bytes.fromhex(b)) for a, b in cls.plan["expected"]
        ]

    def test_worked_example(self):
        self.assertEqual(
            [int.from_bytes(a[2:4], "little") for a, _ in self.pairs], list(joint.PINS)
        )
        for j, stored in ((1, 0x17171727), (2, 0xE8E8E8A3)):
            request, reply = self.pairs[j]
            self.assertEqual(int.from_bytes(request[8:12], "little"), stored)
            self.assertEqual(request[8:12], request[12:16])
            self.assertEqual([reply[19], reply[23], reply[36]], [0x5F, 0x5F, 2])
            self.assertEqual(joint.wire.inspect(MODE, request, reply)["mismatches"], [])

    def test_bank_mapping(self):
        self.assertEqual(len(joint.inputs()), 13648)
        raw = bytearray(joint.inputs()[1661][1])
        raw[54 + 25] = raw[-1 - 25] = 1
        with self.assertRaisesRegex(ValueError, "extra edge"):
            joint.projection(bytes(raw))
        raw[0] ^= 1
        with self.assertRaisesRegex(ValueError, "scan"):
            joint.projection(bytes(raw))
        loads = bytearray(joint.inputs()[1661][0])
        loads[0] ^= 4
        with self.assertRaisesRegex(ValueError, "load order"):
            joint.frame(MODE, 1661, bytes(loads))

    def test_changed_plan(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            p = Path(tmp) / "plan.json"
            p.write_bytes(formatted(self.plan))
            self.assertEqual(capture.read(p, self.stamp), self.plan)
            with self.assertRaisesRegex(ValueError, "plan hash"):
                capture.read(p, "0" * 64)
            altered = formatted(dict(self.plan, approved=True))
            p.write_bytes(altered)
            with self.assertRaisesRegex(ValueError, "modified plan"):
                capture.read(p, digest(altered))
        with self.assertRaisesRegex(ValueError, "pseudonym"):
            capture.forecast(MODE, "unnecessary punctuation", "examples")

    def test_extra_counter(self):
        req, response = self.pairs[1]
        damaged = protect(response[:36] + b"\0" + response[37:-1])
        with self.assertRaisesRegex(ValueError, "extra-edge"):
            joint.validate(MODE, [(req, response)], damaged)
        with self.assertRaisesRegex(ValueError, "missing or extra bytes"):
            joint.validate(MODE, [(req, response)], response[:-1])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            joint.validate(MODE, [(req, response)] * 2, response * 2)

    def test_loopback(self):
        def respond(endpoint):
            for req, response in self.pairs:
                packet = bytearray()
                while len(packet) < 20:
                    chunk = endpoint.recv(20 - len(packet))
                    self.assertTrue(chunk)
                    packet.extend(chunk)
                self.assertEqual(bytes(packet), req)
                endpoint.sendall(response[:11])
                endpoint.sendall(response[11:])

        client, peer = socket.socketpair()
        with client, peer, ThreadPoolExecutor(max_workers=1) as executor:
            peer.settimeout(20)
            log = io.BytesIO()
            server = executor.submit(respond, peer)
            acquire.capture_fd(
                client.fileno(), log, self.plan, self.stamp, acquire.LOOP, timeout=15
            )
            server.result(timeout=20)
        raw = log.getvalue()
        out = capture.report(self.plan, self.stamp, acquire.LOOP, raw)
        self.assertEqual(out["matched"], 9)
        self.assertTrue(out["complete_match"])
        self.assertIs(out["hardware_authenticated"], False)
        self.assertIs(out["timing_evidence"], False)
        self.assertIs(out["silicon_evidence"], False)
        self.assertEqual(out["decision"], "HOLD")
        with self.assertRaisesRegex(ValueError, "identity"):
            capture.report(self.plan, self.stamp, acquire.HARDWARE, raw)
        with self.assertRaisesRegex(ValueError, "truncated"):
            capture.report(
                self.plan, self.stamp, acquire.LOOP, raw.splitlines(keepends=True)[0]
            )

    def test_stop_and_report_global_index(self):
        def event(i, reply):
            return acquire.encode(
                self.stamp, acquire.LOOP, i, self.pairs[i][0], reply, "ok"
            )

        damaged = bytearray(self.pairs[2][1])
        damaged[19] ^= 16
        damaged[23] ^= 4
        log = (
            event(0, self.pairs[0][1])
            + event(1, self.pairs[1][1])
            + event(2, protect(bytes(damaged[:-1])))
        )
        result = capture.report(self.plan, self.stamp, acquire.LOOP, log)
        self.assertFalse(result["complete_match"])
        self.assertEqual(result["matched"], 2)
        self.assertEqual(
            result["first_error"],
            {
                "index": 2,
                "sequence": 6229,
                "mismatches": [0, 4],
                "status": "bank-mismatch",
            },
        )
        with self.assertRaisesRegex(ValueError, "after a failed"):
            capture.report(
                self.plan, self.stamp, acquire.LOOP, log + event(3, self.pairs[3][1])
            )

    def test_failure_code(self):
        command, answer = self.pairs[0]
        other = protect(answer[:36] + b"\x00" + answer[37:-1])
        failed = acquire.encode(self.stamp, acquire.LOOP, 0, command, other, "ok")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            plan = Path(tmp) / "plan.json"
            plan.write_bytes(formatted(self.plan))
            raw = Path(tmp) / "capture.jsonl"
            raw.write_bytes(failed)
            attempt = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "fpga.carrytile.joint_capture",
                    "replay",
                    str(plan),
                    str(raw),
                    "--sha256",
                    self.stamp,
                    "--loopback",
                ],
                capture_output=True,
                check=False,
            )
            self.assertEqual(attempt.returncode, 2, attempt.stderr)
            report = json.loads(attempt.stdout)
            self.assertIs(report["complete_match"], False)
            self.assertEqual(report["first_error"]["sequence"], 45)
            self.assertEqual(report["first_error"]["mismatches"], [25])
            self.assertEqual(raw.read_bytes(), failed)

    def test_independent_oracle(self):
        rows, clocks = joint_read.vectors(MODE)
        self.assertEqual(rows, list(joint.cases(MODE)))
        self.assertEqual(
            joint_read.inputs(MODE, rows, clocks)[0], joint.manifest(MODE, rows)
        )
        self.assertEqual([rows[i] for i in joint_read.PINS], self.pairs)
        other, _ = joint_read.vectors("carryflipbase")
        self.assertNotEqual(other[0], rows[0])
        data = b"".join(r for _, r in self.pairs)
        z = zlib.compress(data)
        self.assertEqual(joint_read.inflate(z, len(data)), data)
        for b, size in (
            (z[:-1], len(data)),
            (z + z, len(data)),
            (z, len(data) - 1),
            (z, len(data) + 1),
        ):
            with self.assertRaisesRegex(ValueError, "capture length"):
                joint_read.inflate(b, size)
