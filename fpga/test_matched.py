"""Check the published bytes, host port handling and fault isolation without hardware."""

import contextlib
import io
import json
import socket
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import matched as board
import matched_audit as audit

from firmware import matched as driver

HOST = "darwin-arm64"


class MemoryLog:
    def __init__(self):
        self.data = io.StringIO()

    def open(self, mode):
        if mode != "x" or self.data.tell():
            raise ValueError("must be new")
        return contextlib.nullcontext(self.data)

    def read_text(self):
        return self.data.getvalue()


class Acquisition(unittest.TestCase):
    def test_serial(self):
        panel = "base"
        h, raw = audit.source(HOST, panel)
        messages = [json.loads(l) for l in raw.splitlines()]
        for fail in (True, False):
            host, dut = socket.socketpair()
            dut.settimeout(6)

            def transmit(dut=dut, fail=fail):
                for i, r in enumerate(messages):
                    got = b""
                    while len(got) < 8:
                        part = dut.recv(8 - len(got))
                        self.assertTrue(part)
                        got += part
                    self.assertEqual(got.hex(), r["request_hex"])
                    reply = bytearray.fromhex(r["reply_hex"])
                    if fail and i == 6:
                        reply[17] ^= 1
                        dut.sendall(audit.DEMO.framed(reply[:-1]))
                        return
                    dut.sendall(reply[:5])
                    dut.sendall(reply[5:])

            log = MemoryLog()
            with (
                host,
                dut,
                ThreadPoolExecutor(max_workers=1) as pool,
                patch.object(audit, "source", return_value=(h, raw)),
                patch.object(
                    audit.DEMO,
                    "uart",
                    return_value=contextlib.nullcontext(host.fileno()),
                ),
            ):
                done = pool.submit(transmit)
                if fail:
                    self.assertRaisesRegex(
                        ValueError,
                        "lane 10",
                        audit.collect,
                        "simulated",
                        log,
                        HOST,
                        panel,
                        "fixture",
                    )
                else:
                    result = audit.collect("simulated", log, HOST, panel, "fixture")
                    self.assertEqual(result["verified_replies"], 43)
                    self.assertFalse(result["authenticated"])
                done.result(timeout=8)
                self.assertEqual(len(log.read_text().splitlines()), 7 if fail else 43)
                if not fail:
                    rows = log.read_text().splitlines()
                    for corrupt in [
                        rows[::-1],
                        rows[1:],
                        rows + rows,
                        rows[:-1] + [rows[-1].replace('"fixture"', '"other"')],
                    ]:
                        log.data = io.StringIO("\n".join(corrupt))
                        self.assertRaises(ValueError, audit.replay, log, HOST, panel)

    def test_all_bytes(self):
        for side in board.SIDES:
            _, raw = audit.source(HOST, side)
            for tag, ((mode, v), line) in enumerate(
                zip(board.corpus(side), raw.splitlines(), strict=True)
            ):
                row = json.loads(line)
                tx = bytes.fromhex(row["request_hex"])
                rx = bytes.fromhex(row["reply_hex"])
                audit.validate(tag, mode, v, tx, rx)
                for j in range(23):
                    change = bytearray(rx[:-1])
                    change[j] ^= 1
                    self.assertRaises(
                        ValueError,
                        audit.validate,
                        tag,
                        mode,
                        v,
                        tx,
                        audit.DEMO.framed(change),
                    )
                self.assertRaises(ValueError, audit.validate, tag, mode, v, tx, rx[:-1])
                self.assertRaises(
                    ValueError, audit.validate, tag, mode, v, tx, bytes(24)
                )
        self.assertRaises(ValueError, audit.parse, '{"x":1,"x":2}')


class Fixture:
    def __init__(self, event):
        self.event = event
        self.closed = False
        self.reads = 0
        self.bursts = 0

    def begin(self):
        return "ready_low"

    def slow(self, active, cmd, value):
        if not active:
            self.q = [0] * 15
        elif cmd == 31:
            self.q = [value] * 15
        elif cmd == 48:
            self.code = 0xA0
        elif cmd == 47:
            self.advance(value)
        else:
            raise AssertionError(cmd)

    def advance(self, v):
        for n, x in enumerate(self.q):
            if n == 0:
                y = v
            elif n in (1, 14):
                y = v ^ x
            elif n <= 5:
                y = 39 * v + 45 * x
            elif n <= 9:
                y = 37 * v + 45 * x
            else:
                y = 53 * v + 59 * x
            self.q[n] = y & 255
        self.code = 0xA0 | ((self.code * 2 + 1) & 7)

    def pair(self, cmd, value, period):
        if (cmd, value, period) != (47, 205, 10000):
            raise AssertionError("burst")
        self.bursts += 1
        for _ in range(3 if self.event == "extra" else 2):
            self.advance(value)
        if self.event == "math":
            self.q[8] ^= 1
        return b"simulated trace"

    def read(self, k):
        self.reads += 1
        if self.event == "bad_preload" and self.reads == 3:
            return self.q[k] ^ 1
        if self.event == "drift" and self.reads == 6 * 16 + 3:
            return self.q[k] ^ 1
        return self.code if k == 15 else self.q[k]

    def isolate(self):
        self.closed = True
        return "missed" if self.event == "contact" else "isolated"


class Firmware(unittest.TestCase):
    def test_handoff(self):
        for event in ("ok", "bad_preload", "math", "extra", "drift", "contact"):
            dev = Fixture(event)
            trace = {}

            def go(dev=dev, trace=trace):
                return driver.paired(dev, 205, 2, 10000, trace.__setitem__)

            if event in ("bad_preload", "contact"):
                self.assertRaises(RuntimeError, go)
            else:
                r = go()
                self.assertFalse(r["trace_checked"])
                self.assertEqual(len(trace), 8)
                self.assertEqual(r["controls"], event in ("ok", "math"))
                if event == "math":
                    self.assertEqual(r["mismatch"], [8])
                if event == "extra":
                    self.assertIn(15, r["mismatch"])
                if event == "drift":
                    self.assertFalse(r["same"])
            self.assertTrue(dev.closed)
            self.assertEqual(dev.bursts, int(event != "bad_preload"))
            self.assertIn("slow0", trace)


if __name__ == "__main__":
    unittest.main()
