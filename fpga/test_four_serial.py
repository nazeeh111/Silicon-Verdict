"""Exercise byte I/O on socket pairs without labelling a loopback as a board."""

import json
import socket
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

import four_serial as r


class Wire(unittest.TestCase):
    def test_decoded(self):
        for host, ids in r.DIGESTS.items():
            for mode in ids:
                demo = r.demo(mode, host)
                self.assertEqual(demo["validated_replies"], 52)
                self.assertEqual(demo["evidence"], r.DEMO)
                self.assertFalse(demo["hardware_authenticated"])
                self.assertEqual(demo["examples"][1]["bytes"][6:14], [28] * 8)

    def test_io(self):
        for mode in r.packet.POSITIONS:
            left, right = socket.socketpair()

            def responder(right=right, mode=mode):
                with right:
                    for tx, rx in r.transcript(mode, "linux-x64"):
                        request = b""
                        while len(request) < len(tx):
                            piece = right.recv(len(tx) - len(request))
                            if not piece:
                                raise ValueError("missing bytes")
                            request += piece
                        self.assertEqual(tx, request)
                        right.sendall(rx[:7])
                        right.sendall(rx[7:])

            with ThreadPoolExecutor(max_workers=1) as pool:
                pending = pool.submit(responder)
                with left:
                    for tx in r.packet.requests(mode):
                        data = r.transact(left.fileno(), tx, timeout=15)
                        r.packet.verify(mode, tx, data)
                pending.result(20)

    def test_faults_and_provenance(self):
        mode, host = "four", "linux-x64"
        key = r.image(mode, host)
        frames = r.transcript(mode, host)
        rows = [r.line(mode, host, "fixture", key, t, v, r.DEMO) for t, v in frames]
        with self.assertRaises(ValueError):
            r.check(rows, mode, host, r.LABEL)
        for wrong in [rows[::-1], rows[:-1], rows + [rows[0]], [rows[1], *rows[1:]]]:
            with self.assertRaises(ValueError):
                r.check(wrong, mode, host, r.DEMO)
        with TemporaryDirectory() as work:
            file = Path(work) / "fixture.jsonl"
            file.write_text("".join(json.dumps(q) + "\n" for q in rows))
            with self.assertRaises(ValueError):
                r.replay(file, mode, host)
            with self.assertRaises(FileExistsError):
                r.capture(mode, host, "not-opened", "mock", file)
        with self.assertRaises(ValueError):
            r.unique([("a", 1), ("a", 1)])


if __name__ == "__main__":
    unittest.main()
