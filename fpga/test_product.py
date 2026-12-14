"""Fault controls and host protocol coverage, including short serial replies."""

import contextlib
import io
import json
import socket
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import demo
import product
import product_read as audit

from firmware import mask


class MemoryLog:
    def __init__(self):
        self.data = io.StringIO()

    def open(self, mode):
        if mode != "x" or self.data.tell():
            raise ValueError("new files only")
        return contextlib.nullcontext(self.data)

    def read_text(self):
        return self.data.getvalue()


class Check(unittest.TestCase):
    def test_oracles(self):
        for u in range(65536):
            v = (9817 * u + 33823) & 65535
            payload = mask.prepare(u, v)
            want = audit.advance(v, audit.advance(u, 0) ^ v)
            self.assertEqual(
                mask.predict(payload, 2)[:12], list(want.to_bytes(2, "little")) * 6
            )
        for n in (False, 1.5, -1, 65536):
            self.assertRaises(ValueError, mask.prepare, n, 0)
            self.assertRaises(ValueError, mask.prepare, 0, n)
        for m in (96.0, 0, 95, 100, 111, 127, 255):
            self.assertRaises(ValueError, mask.expected, m, [0, 1, 0, 1])

    def test_modifications(self):
        for i, ((mode, payload), r) in enumerate(
            zip(product.corpus(), product.frames(), strict=True)
        ):
            tx = bytes.fromhex(r["request_hex"])
            rx = bytes.fromhex(r["reply_hex"])
            audit.validate(i, mode, payload, tx, rx)
            for j in range(23):
                bad = bytearray(rx[:-1])
                bad[j] ^= 1
                self.assertRaises(
                    ValueError, audit.validate, i, mode, payload, tx, demo.framed(bad)
                )
            for broken in (rx[:-1], rx + b"A", rx[:-1] + bytes([rx[-1] ^ 1])):
                self.assertRaises(
                    ValueError, audit.validate, i, mode, payload, tx, broken
                )
        self.assertRaises(ValueError, audit.parse, '{"x":1,"x":2}')

    def test_serial(self):
        for fail in ("none", "data", "short"):
            a, b = socket.socketpair()
            b.settimeout(5)
            log = MemoryLog()

            def send(b=b, fail=fail):
                for i, row in enumerate(product.frames()):
                    buf = b""
                    while len(buf) < 8:
                        part = b.recv(8 - len(buf))
                        self.assertTrue(part)
                        buf += part
                    self.assertEqual(buf.hex(), row["request_hex"])
                    reply = bytearray.fromhex(row["reply_hex"])
                    if fail != "none" and i == 7:
                        if fail == "data":
                            reply[14] ^= 1
                            b.sendall(demo.framed(reply[:-1]))
                        else:
                            b.sendall(reply[:15])
                            b.shutdown(socket.SHUT_WR)
                        return
                    b.sendall(reply[:4])
                    b.sendall(reply[4:])

            with (
                a,
                b,
                ThreadPoolExecutor(max_workers=1) as pool,
                patch.object(audit, "source", return_value=("18" * 32, b"")),
                patch.object(
                    demo, "uart", return_value=contextlib.nullcontext(a.fileno())
                ),
            ):
                end = pool.submit(send)
                args = ("simulated", log, "virtual", "specimen")
                if fail == "none":
                    result = audit.collect(*args)
                    self.assertEqual(result["verified_replies"], 51)
                    self.assertFalse(result["authenticated"])
                else:
                    self.assertRaisesRegex(
                        ValueError,
                        "word 3" if fail == "data" else "frame",
                        audit.collect,
                        *args,
                    )
                end.result(timeout=6)
                lines = log.read_text().splitlines()
                self.assertEqual(len(lines), 51 if fail == "none" else 8)
                if fail == "short":
                    self.assertEqual(len(json.loads(lines[-1])["reply_hex"]), 30)
                if fail == "none":
                    for altered in (
                        lines[::-1],
                        lines[1:],
                        lines + lines,
                        lines[:-1] + [lines[-1].replace("specimen", "else")],
                        lines[:-1] + [lines[-1].replace(audit.CLASS, "silicon")],
                    ):
                        log.data = io.StringIO("\n".join(altered))
                        self.assertRaises(ValueError, audit.replay, log, "virtual")


class Bus:
    def __init__(self, event):
        self.event = event
        self.reads = 0
        self.bursts = 0
        self.closed = False

    def begin(self):
        return "fault" if self.event == "not_ready" else "ready_low"

    def slow(self, enabled, command, byte):
        if not enabled:
            self.reg = [0] * 16
        elif command == 0x30:
            self.reg[15] = 160
        elif command == 0x2F:
            self.update(byte)
        elif command in (64, 65):
            for k in range(6):
                self.reg[k * 2 + command - 64] = byte
        elif command in (28, 29, 30):
            self.reg[command - 16] = byte
        else:
            raise RuntimeError("write command")

    def update(self, byte):
        m = int.from_bytes(self.reg[12:14], "little")
        for k in range(0, 12, 2):
            u = int.from_bytes(self.reg[k : k + 2], "little")
            self.reg[k : k + 2] = audit.advance(u, m).to_bytes(2, "little")
        self.reg[14] = (self.reg[14] & 240) ^ byte
        self.reg[15] = 160 | ((self.reg[15] * 2 + 1) & 7)

    def pair(self, cmd, byte, width):
        if (cmd, byte, width) != (47, 255, 30000):
            raise RuntimeError("pair parameters")
        self.bursts += 1
        for _ in range(3 if self.event == "extra" else 2):
            self.update(byte)
        if self.event in ("math", "mask"):
            self.reg[3 if self.event == "math" else 13] ^= 8
        return b"simulation"

    def read(self, address):
        self.reads += 1
        if self.event == "preload" and self.reads == 26:
            return self.reg[address] ^ 2
        if self.event == "drift" and self.reads == 15 * 16 + 1:
            return self.reg[address] ^ 2
        return self.reg[address]

    def isolate(self):
        self.closed = True
        return "missed" if self.event == "contact" else "isolated"


class Firmware(unittest.TestCase):
    def test_controls(self):
        for event in (
            "normal",
            "not_ready",
            "preload",
            "extra",
            "math",
            "mask",
            "drift",
            "contact",
        ):
            device = Bus(event)
            trace = {}
            args = (device, 259, 771, 30000, trace.__setitem__)
            if event in ("not_ready", "preload", "contact"):
                self.assertRaises(RuntimeError, mask.run, *args)
            else:
                r = mask.run(*args)
                self.assertEqual(len(trace), 17)
                self.assertEqual(r["controls"], event in ("normal", "math"))
                self.assertEqual(
                    r["mismatch"],
                    {
                        "normal": [],
                        "extra": [*range(0, 12, 2), 14, 15],
                        "math": [3],
                        "mask": [13],
                        "drift": [0],
                    }[event],
                )
                self.assertEqual(r["changed_bits"], 771 ^ 777)
                self.assertFalse(r["trace_checked"] or r["authorized"])
            self.assertTrue(device.closed)
            self.assertEqual(device.bursts, int(event not in ("not_ready", "preload")))


if __name__ == "__main__":
    unittest.main()
