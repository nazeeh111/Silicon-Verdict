"""A missing tail may be rerun. An existing failure blocks continuation."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from . import continue_wire as c


class Resume(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.log = (c.w.cohort.HERE / "wire-first.txt").read_bytes()
        self.rows = c.w.groups("four")[1]
        buf = c.w.read(self.log, self.rows)
        self.first = {
            "batch": 1,
            "log": c.sha(self.log),
            "wire": c.sha(buf),
            "bytes": len(buf),
            "status": 0,
        }
        self.batches = {1: self.rows, 2: self.rows, 3: self.rows}
        (self.tmp / "01.json").write_bytes(c.formatted(self.first))
        (self.tmp / "01.log").write_bytes(self.log)

    def test_no_partial_frames(self):
        for payload in (b"", self.log[:32], self.log):
            (self.tmp / "02.log").write_bytes(payload)
            done, cut = c.prefix(self.tmp, self.batches)
            self.assertEqual(done, [self.first])
            self.assertEqual(
                cut,
                {
                    "batch": 2,
                    "partial_bytes": len(payload),
                    "partial_log": c.sha(payload),
                },
            )
            self.assertEqual((self.tmp / "02.log").read_bytes(), payload)

    def test_reject_damage(self):
        done, cut = c.prefix(self.tmp, self.batches)
        self.assertEqual(len(done), 1)
        self.assertIsNone(cut["partial_log"])
        with self.assertRaises(ValueError):
            c.prefix(self.tmp, {1: self.rows})
        for change in (
            {"status": 1},
            {"log": "0" * 64},
            {"wire": "1" * 64},
            {"failure": "ValueError"},
        ):
            (self.tmp / "01.json").write_bytes(c.formatted({**self.first, **change}))
            with self.assertRaises(ValueError):
                c.prefix(self.tmp, self.batches)
        (self.tmp / "01.json").write_bytes(c.formatted(self.first))
        (self.tmp / "02.log").write_bytes(b"%Error")
        with self.assertRaises(ValueError):
            c.prefix(self.tmp, self.batches)
        (self.tmp / "02.log").write_bytes(b"")
        (self.tmp / "03.log").write_bytes(self.log)
        with self.assertRaises(ValueError):
            c.prefix(self.tmp, self.batches)

    def test_provenance(self):
        record = {
            "mode": "four",
            "approved": False,
            "physical": False,
            "decision": "HOLD",
            "reused": 1,
            "prefix": c.sha(c.formatted([self.first])),
            "restart": {
                "batch": 2,
                "partial_bytes": 31,
                "partial_log": c.sha(self.log[:31]),
            },
            "prior_build": "b" * 64,
            "fresh_build": "a" * 64,
        }
        second = {**record, "prior_build": "a" * 64, "fresh_build": "c" * 64}

        def verify(chain):
            return c.verify_chain("four", chain, "c" * 64, [self.first])

        self.assertEqual(verify([record, second]), 1)
        for delta in [
            {"approved": 0},
            {"physical": True},
            {"mode": "exchange4"},
            {"reused": True},
            {"reused": 2},
            {"prefix": "a" * 64},
            {"restart": {**record["restart"], "batch": 9}},
            {"extra": 2},
            {"fresh_build": "0" * 64},
        ]:
            with self.assertRaises(ValueError):
                verify([{**record, **delta}, second])
        with self.assertRaises(ValueError):
            verify([second, record])
        with self.assertRaises(ValueError):
            verify([])

    def test_executable_identity(self):
        a = {"compiled_test": "a", "verilator": "b", "compiler_log": "c"}
        c.match(a, {**a, "compiler_log": "d"})
        for field in ("compiled_test", "verilator"):
            with self.assertRaises(ValueError):
                c.match(a, {**a, field: "x"})
