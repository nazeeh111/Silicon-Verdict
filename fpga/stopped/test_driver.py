"""Host acquisition, failed attempts, historical frame rejection and waveform binding."""

import json
import socket
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from manufacturing.records import digest, formatted

from . import driver as d
from . import fixture as toy
from . import protocol as p


class Driver(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name) / "attempt"

    def test_held_traces(self):
        for mode in p.MODES:
            record = d.demo(mode)
            self.assertEqual(record["frames"], 18)
            self.assertFalse(record["physical"])
            self.assertEqual(record["evidence"], d.DEMO)

    def test_full(self):
        result = toy.rehearsal(self.out, "exchange4")
        self.assertEqual(result["period_ps"], [1472, 1528])
        self.assertAlmostEqual(result["rail_pj"], 1.03)
        self.assertAlmostEqual(result["rail_interval_pj"][0], 0.98)
        pin, end = result["plan_sha256"], result["terminal"]
        self.assertEqual(d.replay(self.out, pin, end)["wrong_bits"], [7])
        with self.assertRaisesRegex(ValueError, "end of journal"):
            d.replay(self.out, pin, "0" * 64)
        pth = self.out / "pair.csv"
        pth.write_bytes(pth.read_bytes().replace(b",900,", b",899,", 1))
        with self.assertRaisesRegex(ValueError, "event"):
            d.replay(self.out, pin, end)

    def test_transport_corruption(self):
        result = toy.rehearsal(self.out, "four")
        records = self.out / "events.jsonl"
        data = records.read_bytes()
        rows = data.splitlines()
        self.assertGreater(len(rows), 64)
        damaged = next(x for x in rows if b'"rx":' in x)
        records.write_bytes(data.replace(damaged + b"\n", b"", 1))
        with self.assertRaisesRegex(ValueError, "changed observation"):
            d.replay(self.out, result["plan_sha256"], result["terminal"])

    def test_keep_incomplete(self):
        for k in [
            "isolate",
            "partial",
            "drift",
            "reference",
            "extra",
            "preflight",
            "control",
        ]:
            with self.subTest(fault=k):
                plan = toy.example()
                rig = toy.Fixture(
                    plan, wrong=[(0, 1)] if k == "control" else [], broken=k
                )
                with self.assertRaises(ValueError):
                    d.run(plan, digest(formatted(plan)), rig.wire, rig, self.out / k)
                self.assertTrue(rig.isolated)
                events = (self.out / k / "events.jsonl").read_text().splitlines()
                self.assertTrue(events)
                self.assertFalse(any('"isolated": true' in line for line in events))
                if k == "partial":
                    self.assertEqual(
                        len(bytes.fromhex(json.loads(events[-1])["rx"])), 20
                    )

    def test_disabled_and_guard(self):
        for k in ("disabled", "guard"):
            f = toy.example(rail=False)
            if k == "disabled":
                f["packet"] = p.fw.packet("four", 17, 205, 2, 2, 0).hex()
            else:
                f["requested_ps"] = f["guard_ps"]
            unit = toy.Fixture(f, wrong=[(6, 8)])
            with self.assertRaises(ValueError):
                d.run(f, digest(formatted(f)), unit.wire, unit, self.out / k)
            self.assertTrue(unit.isolated)

    def test_missing_calibration_never_arms(self):
        f = toy.example(rail=False)
        pin = digest(formatted(f))
        f["calibration"]["u_ps"] = -1
        unit = toy.Fixture(f)
        for h in (pin, digest(formatted(f))):
            with self.assertRaises(ValueError):
                d.run(f, h, unit.wire, unit, self.out)
            self.assertEqual(unit.calls, 0)
            self.assertFalse(self.out.exists())

    def test_clock_only(self):
        f = toy.example(rail=False)
        unit = toy.Fixture(f)
        ans = d.run(f, digest(formatted(f)), unit.wire, unit, self.out)
        self.assertIsNone(ans["rail_pj"])
        self.assertNotIn("rail_interval_pj", ans)
        self.assertFalse(ans["hardware_authenticated"])

    def test_fragmented_reply(self):
        a, b = socket.socketpair()
        with a, b, ThreadPoolExecutor(1) as worker:
            frame = bytes(range(29))

            def write():
                self.assertEqual(b.recv(8, socket.MSG_WAITALL), b"12345678")
                b.sendall(frame[:4])
                b.sendall(frame[4:])

            task = worker.submit(write)
            self.assertEqual(d.transact(a.fileno(), b"12345678", 15), frame)
            task.result()
            b.sendall(b"!")
            with self.assertRaisesRegex(ValueError, "stale"):
                d.transact(a.fileno(), b"12345678")


if __name__ == "__main__":
    unittest.main()
