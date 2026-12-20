"""Exercise POSIX byte I/O against the actual controller simulation corpus."""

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


class TestAcquisition(unittest.TestCase):
    def test_transport(self):
        for mode in uart.wire.LAYOUTS:
            plan = uart.forecast(mode, "test")
            stamp = digest(formatted(plan))
            trace = uart.frames(mode)["sessions"]
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                target = root / "bytes.jsonl"
                master, slave = os.openpty()
                path = os.ttyname(slave)
                try:

                    def peer(master=master, trace=trace):
                        for command, answer in trace:
                            need = bytes.fromhex(command)
                            observed = b""
                            while len(observed) < 27:
                                if not select.select([master], [], [], 45.0)[0]:
                                    raise TimeoutError("missing command")
                                part = os.read(master, 27 - len(observed))
                                if not part:
                                    raise OSError("premature disconnect")
                                observed += part
                            self.assertEqual(need, observed)
                            raw = bytes.fromhex(answer)
                            self.assertEqual(os.write(master, raw[:3]), 3)
                            self.assertEqual(os.write(master, raw[3:]), 51)

                    with (
                        ThreadPoolExecutor(max_workers=1) as pool,
                        target.open("xb") as out,
                        uart.port(path) as fd,
                    ):
                        pending = pool.submit(peer)
                        try:
                            uart.capture_fd(
                                fd, out, plan, stamp, uart.LOOP, timeout=30.0
                            )
                        finally:
                            os.close(slave)
                            slave = None
                        pending.result(timeout=30)
                finally:
                    if slave is not None:
                        os.close(slave)
                    os.close(master)
                self.assertEqual(len(uart.demo(mode)["replies"]), 10)
                summary = uart.review(target, plan, stamp, uart.LOOP)
                self.assertEqual(summary["responses"], 544)
                self.assertFalse(summary["hardware_authenticated"])
                with self.assertRaisesRegex(ValueError, "transcript"):
                    uart.review(target, plan, stamp, uart.DECLARED)
                rows = target.read_bytes().splitlines(keepends=True)
                for trial in (rows[:-1], rows + [rows[0]], rows[::-1], rows[:1] * 544):
                    damaged = root / "altered"
                    damaged.write_bytes(b"".join(trial))
                    with self.assertRaises(ValueError):
                        uart.review(damaged, plan, stamp, uart.LOOP)

    def test_first_failure_is_saved(self):
        info = uart.forecast("carryspan", "fixture")
        stamp = digest(formatted(info))
        frame = bytes.fromhex(info["expected"][0][1])
        errors = [
            (frame[:10], "timeout"),
            (frame + bytes([1]), "overflow"),
            (frame[:-1] + bytes([frame[-1] ^ 1]), "ok"),
        ]
        for data, state in errors:
            left, right = socket.socketpair()
            output = io.BytesIO()
            with left, right:
                right.sendall(data)
                with self.assertRaises(ValueError):
                    uart.capture_fd(
                        left.fileno(), output, info, stamp, uart.LOOP, timeout=0.2
                    )
                self.assertEqual(right.recv(27).hex(), info["expected"][0][0])
            entry = json.loads(output.getvalue())
            self.assertEqual(
                (entry["response"], entry["index"], entry["link"]),
                (data.hex(), 0, state),
            )

    def test_plan_and_collision(self):
        info = uart.forecast("carryflipspan", "test")
        stamp = digest(formatted(info))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "run"
            path.write_bytes(formatted(info))
            with self.assertRaises(FileExistsError):
                uart.acquire(path, stamp, path, "never-open")
            with self.assertRaisesRegex(ValueError, "digest"):
                uart.read_plan(path, "a" * 64)
            info["expected"][2][1] = "54"
            body = formatted(info)
            path.write_bytes(body)
            with self.assertRaisesRegex(ValueError, "plan"):
                uart.read_plan(path, digest(body))
        with self.assertRaises(ValueError):
            uart.forecast("carryspan", "../not-a-board")


if __name__ == "__main__":
    unittest.main()
