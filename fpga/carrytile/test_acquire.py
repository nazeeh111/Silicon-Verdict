"""Exercise the host against published FPGA frames on real, local POSIX descriptors."""

import io
import json
import os
import select
import socket
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from manufacturing.records import digest, formatted

from . import acquire as uart


def incoming(fd):
    packet = bytearray()
    while len(packet) < uart.REQUEST:
        if not select.select([fd], [], [], 45)[0]:
            raise TimeoutError("missing request")
        data = os.read(fd, uart.REQUEST - len(packet))
        if not data:
            raise OSError("unexpected EOF")
        packet.extend(data)
    return bytes(packet)


class Capture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = uart.forecast("carrytile", "fixture")
        cls.stamp = digest(formatted(cls.plan))

    def test_transport(self):
        total = 0
        for mode in uart.wire.LAYOUTS:
            with self.subTest(mode=mode):
                plan = (
                    self.plan if mode == "carrytile" else uart.forecast(mode, "fixture")
                )
                stamp = digest(formatted(plan))
                master, slave = os.openpty()
                output = io.BytesIO()

                def serve(master=master, entries=plan["expected"]):
                    for command, answer in entries:
                        self.assertEqual(incoming(master), bytes.fromhex(command))
                        data = bytes.fromhex(answer)
                        self.assertEqual(os.write(master, data[:3]), 3)
                        self.assertEqual(os.write(master, data[3:]), 36)

                try:
                    with (
                        ThreadPoolExecutor(max_workers=1) as pool,
                        uart.port(os.ttyname(slave)) as fd,
                    ):
                        pending = pool.submit(serve)
                        uart.capture_fd(fd, output, plan, stamp, uart.LOOP, timeout=30)
                        pending.result(timeout=45)
                finally:
                    os.close(slave)
                    os.close(master)
                content = output.getvalue()
                result = uart.review(content, plan, stamp, uart.LOOP)
                self.assertTrue(result["complete_match"])
                self.assertEqual(result["matched"], len(plan["expected"]))
                self.assertEqual(result["log_sha256"], digest(content))
                self.assertFalse(
                    any(
                        result[key]
                        for key in (
                            "hardware_authenticated",
                            "silicon_evidence",
                            "timing_evidence",
                        )
                    )
                )
                total += result["matched"]
                with self.assertRaisesRegex(ValueError, "transcript"):
                    uart.review(content, plan, stamp, uart.HARDWARE)
                rows = content.splitlines(keepends=True)
                for altered in (
                    [],
                    rows[:-1],
                    rows + [rows[0]],
                    rows[::-1],
                    rows[:1] * len(rows),
                ):
                    with self.assertRaises(ValueError):
                        uart.review(b"".join(altered), plan, stamp, uart.LOOP)
        self.assertEqual(total, 6146)

    def test_first_failure(self):
        plan = self.plan
        stamp = self.stamp
        first, second = plan["expected"][:2]
        base = bytes.fromhex(second[1])
        bad = bytearray(base)
        bad[19] ^= 1
        peer_errors = [
            (base[:7], "timeout", "timeout"),
            (base + b"Z", "overflow", "overflow"),
            (bytes(bad), "ok", "invalid-frame"),
            (uart.wire.protect(bytes(bad[:-1])), "ok", "bank-mismatch"),
            (bytes.fromhex(first[1]), "ok", "invalid-frame"),
        ]
        for payload, state, verdict in peer_errors:
            with self.subTest(verdict=verdict):
                left, right = socket.socketpair()
                out = io.BytesIO()

                def peer(s=right, response=payload):
                    self.assertEqual(incoming(s.fileno()).hex(), first[0])
                    s.sendall(bytes.fromhex(first[1]))
                    self.assertEqual(incoming(s.fileno()).hex(), second[0])
                    s.sendall(response)

                with left, right, ThreadPoolExecutor(max_workers=1) as pool:
                    future = pool.submit(peer)
                    uart.capture_fd(
                        left.fileno(), out, plan, stamp, uart.LOOP, timeout=2
                    )
                    future.result(timeout=30)
                    self.assertFalse(select.select([right], [], [], 0)[0])
                content = out.getvalue()
                entries = content.splitlines()
                self.assertEqual(len(entries), 2)
                observed = json.loads(entries[-1])
                self.assertEqual(
                    (observed["response"], observed["link"]), (payload.hex(), state)
                )
                result = uart.review(content, plan, stamp, uart.LOOP)
                self.assertEqual(result["matched"], 1)
                self.assertFalse(result["complete_match"])
                self.assertEqual(result["first_error"]["status"], verdict)
                if verdict == "bank-mismatch":
                    self.assertEqual(result["first_error"]["mismatches"], [0])
                with self.assertRaisesRegex(ValueError, "data after"):
                    uart.review(content + content, plan, stamp, uart.LOOP)

    def test_stale_and_false_labels(self):
        left, right = socket.socketpair()
        first = self.plan["expected"][0]
        req, rep = map(bytes.fromhex, first)
        with left, right:
            right.sendall(rep)
            out = io.BytesIO()
            uart.capture_fd(left.fileno(), out, self.plan, self.stamp, uart.LOOP)
            self.assertFalse(select.select([right], [], [], 0)[0])
            verdict = uart.review(out.getvalue(), self.plan, self.stamp, uart.LOOP)
            self.assertEqual(verdict["first_error"]["status"], "stale-input")
        for state, raw in [
            ("overflow", rep),
            ("write-timeout", rep),
            ("timeout", rep),
            ("ok", rep[:4]),
            ("ok", rep + b"x"),
            ("unknown", b""),
        ]:
            row = uart.encode(self.stamp, uart.LOOP, 0, req, raw, state)
            with self.assertRaisesRegex(ValueError, "transcript"):
                uart.review(row, self.plan, self.stamp, uart.LOOP)

    def test_freeze(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.json"
            data = formatted(self.plan)
            path.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "plan hash"):
                uart.open_plan(path, "a" * 64)
            modified = json.loads(data)
            modified["expected"][1][1] = "00"
            path.write_bytes(formatted(modified))
            with self.assertRaisesRegex(ValueError, "changed prediction"):
                uart.open_plan(path, digest(path.read_bytes()))
        with self.assertRaises(ValueError):
            uart.forecast("carrytile", "../invalid")


if __name__ == "__main__":
    unittest.main()
