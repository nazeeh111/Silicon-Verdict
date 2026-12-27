"""POSIX loopback, negative controls and raw archive checks for the portable host."""

import io
import json
import os
import select
import socket
import unittest
from concurrent.futures import ThreadPoolExecutor

from firmware.carryspan import protect
from manufacturing.records import digest, formatted

from . import bench, replay
from . import protocol as wire

LOOP = bench.LABELS["fixture"]


def read_request(master):
    data = b""
    while len(data) < 20:
        if not select.select([master], [], [], 35)[0]:
            raise TimeoutError("missing request")
        part = os.read(master, 20 - len(data))
        if not part:
            raise OSError("port closed")
        data += part
    return data


def full_session(doc):
    stamp = digest(formatted(doc))
    out = io.BytesIO()
    master, slave = os.openpty()

    def serve():
        for tx, rx in doc["expected"]:
            if read_request(master).hex() != tx:
                raise ValueError("wrong request on serial line")
            for part in (bytes.fromhex(rx[:14]), bytes.fromhex(rx[14:])):
                if os.write(master, part) != len(part):
                    raise OSError("short fixture write")

    try:
        with bench.serial(os.ttyname(slave)) as fd, ThreadPoolExecutor(1) as pool:
            future = pool.submit(serve)
            bench.capture_fd(fd, out, doc, stamp, LOOP, 10)
            future.result()
    finally:
        os.close(master)
        os.close(slave)
    return bench.review(doc, stamp, out.getvalue(), LOOP)


class Serial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = bench.plan("carrytile-matched", "offline")
        cls.stamp = digest(formatted(cls.doc))
        cls.tx, cls.rx = map(bytes.fromhex, cls.doc["expected"][0])

    def test_pty(self):
        for key in wire.LAYOUTS:
            with self.subTest(mode=key):
                doc = (
                    self.doc
                    if key == self.doc["layout"]
                    else bench.plan(key, "offline")
                )
                verified = full_session(doc)
                self.assertTrue(verified["complete_match"])
                self.assertEqual(verified["matched"], 2409)
                self.assertEqual(verified["source"], LOOP)
                self.assertFalse(verified["hardware_authenticated"])
                self.assertFalse(verified["timing_evidence"])
                print(
                    "PTY", key, verified["matched"], verified["log_sha256"], flush=True
                )

    def check_log(self, raw):
        return bench.review(self.doc, self.stamp, raw, LOOP)

    def test_stale_input(self):
        out = io.BytesIO()
        a, b = socket.socketpair()
        with a, b:
            b.sendall(b"stale")
            bench.capture_fd(a.fileno(), out, self.doc, self.stamp, LOOP)
            self.assertFalse(select.select([b], [], [], 0)[0])
        row = json.loads(out.getvalue())
        self.assertEqual(bytes.fromhex(row["response"]), b"stale")
        self.assertEqual(
            self.check_log(out.getvalue())["first_error"]["failure"], "stale-input"
        )

    def test_stop_and_preserve(self):
        bad = protect(self.rx[:19] + b"\x00" + self.rx[20:-1])
        for data, label in [
            (bad, "bank-mismatch"),
            (bad[:-1] + b"\x01", "invalid-frame"),
            (self.rx + b"0", "overflow"),
            (self.rx[:10], "timeout"),
        ]:
            out = io.BytesIO()

            def respond(peer, raw):
                self.assertEqual(read_request(peer.fileno()), self.tx)
                peer.sendall(raw)

            a, b = socket.socketpair()
            with a, b, ThreadPoolExecutor(1) as pool:
                fut = pool.submit(respond, b, data)
                bench.capture_fd(a.fileno(), out, self.doc, self.stamp, LOOP, 1)
                fut.result()
                self.assertFalse(select.select([b], [], [], 0)[0])
            raw = out.getvalue()
            self.assertEqual(bytes.fromhex(json.loads(raw)["response"]), data)
            err = self.check_log(raw)["first_error"]
            self.assertEqual(err["failure"], label)
            if data == bad:
                self.assertEqual(err["addresses"], [0])
            with self.assertRaises(ValueError):
                self.check_log(raw + raw)
            with self.assertRaises(ValueError):
                bench.review(self.doc, self.stamp, raw, bench.LABELS["operator"])

    def test_tamper(self):
        row = bench.transport.encode(self.stamp, LOOP, 0, self.tx, self.rx, "ok")
        for fake in (
            b"",
            row,
            row + row,
            row.rstrip(),
            row.replace(b'"ok"', b'"timeout"'),
        ):
            with self.assertRaises(ValueError):
                self.check_log(fake)
        changed = formatted({**self.doc, "approved": True})
        for key in (self.stamp, digest(changed)):
            with self.assertRaises(ValueError):
                bench.validate(changed, key)
        material = replay.material(self.doc["layout"])
        for path in material:
            corrupt = {**material, path: material[path] + b"x"}
            with self.assertRaises(ValueError):
                replay.audit(self.doc["layout"], corrupt)

    def test_replay(self):
        for layout in wire.LAYOUTS:
            result = bench.demo(layout)
            self.assertEqual(len(result["decoded"]), 10)
            self.assertFalse(result["timing_evidence"])
            self.assertFalse(result["hardware_authenticated"])
            self.assertEqual(result["source"], "decoded_image_simulation")
