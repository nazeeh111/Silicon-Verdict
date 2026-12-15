"""Host-side tests use captured simulation inputs, an in-memory log and a socket pair."""

import json
import socket
import unittest
from contextlib import nullcontext
from io import BytesIO
from unittest.mock import Mock, patch

import paired_serial as h


class Reader(unittest.TestCase):
    def setUp(self):
        self.mode = "swapped"
        self.host = h.HOSTS[0]
        key = h.identity(self.mode, self.host)
        self.records = [
            h.entry(
                self.mode,
                self.host,
                "test",
                i,
                key,
                cmd,
                h.wire.response(self.mode, cmd),
            )
            for i, cmd in enumerate(h.wire.vectors())
        ]

    def rows(self):
        return b"".join(json.dumps(r).encode() + b"\n" for r in self.records)

    def verify(self, body):
        return h.replay(Mock(read_bytes=lambda: body), self.mode, self.host)

    def test_never_authenticate(self):
        meta = self.verify(self.rows())
        self.assertFalse(meta["authenticated"])
        self.assertFalse(meta["physical_timing"])
        self.assertEqual(meta["verified_replies"], 42)
        self.assertRaises(
            ValueError, self.verify, self.rows().replace(b"{", b'{"sequence":0,', 1)
        )
        self.assertRaises(ValueError, self.verify, self.rows() + b"\n")
        self.records.reverse()
        self.assertRaises(ValueError, self.verify, self.rows())

    def test_mutants(self):
        for k, v in (
            ("sequence", True),
            ("pseudonym", "two"),
            ("layout", "mixed"),
            ("response", "00" * 28),
            ("request", "00" * 12),
            ("source", "physical"),
            ("image_sha256", "0" * 64),
        ):
            original = self.records[1][k]
            self.records[1][k] = v
            self.assertRaises(ValueError, self.verify, self.rows())
            self.records[1][k] = original

    def test_uart(self):
        tx = h.wire.vectors()[2]
        data = h.wire.response(self.mode, tx)
        for n in (28, 25, 0):
            rx, peer = socket.socketpair()
            with rx, peer:
                peer.sendall(data[:n])
                peer.shutdown(socket.SHUT_WR)
                self.assertEqual(h.transact(rx.fileno(), tx), data[:n])
                self.assertEqual(peer.recv(12), tx)

    def test_stop_and_retain_failure(self):
        output = Mock()
        buf = BytesIO()
        handle = Mock(write=lambda s: buf.write(s.encode()))
        output.open.return_value = nullcontext(handle)
        with (
            patch.object(h.demo, "uart", return_value=nullcontext(0)),
            patch.object(h, "transact", return_value=b"\x02"),
        ):
            self.assertRaises(
                ValueError,
                h.capture,
                output,
                self.mode,
                self.host,
                "sample",
                "simulated",
            )
        output.open.assert_called_once_with("x")
        self.assertEqual(json.loads(buf.getvalue())["response"], "02")
        self.assertEqual(handle.flush.call_count, 1)


if __name__ == "__main__":
    unittest.main()
