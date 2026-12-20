"""Fault controls for the stopped byte reader and published extrema."""

import copy
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from . import program, readback
from . import verify as v
from .spread import evidence
from .spread.certificate import HERE


class Readback(unittest.TestCase):
    def test_words(self):
        words = [0, 255, 256, 65535, 65357, 6558, 6558, 4794, 23709, 7]
        decoded = readback.expand(words)
        self.assertEqual(program.compile_cycle(words)[1], decoded)
        for index in (0, 16, 31, 47, 63, len(decoded) - 1):
            changed = bytearray(decoded)
            changed[index] ^= 128
            with self.assertRaisesRegex(ValueError, f"byte {index} at scan"):
                readback.compare(decoded, changed)
        for bad in (decoded[:-1], decoded + b"\0"):
            with self.assertRaisesRegex(ValueError, "byte count"):
                readback.compare(decoded, bad)

    def test_identity(self):
        doc = readback.reference("mixed-rtl")
        other = readback.reference("swapped-rtl")
        self.assertEqual(doc["readback"], other["readback"])
        with TemporaryDirectory() as d:
            p = Path(d)
            (p / "run.json").write_bytes(v.package(other))
            with self.assertRaisesRegex(ValueError, "simulator receipt"):
                readback.compare_run("mixed-rtl", doc, b"", p)

    def test_scope(self):
        rows = json.loads((HERE / "streams.json").read_bytes())
        for case in evidence.DIGESTS:
            doc = readback.reference(case)
            key = f"{doc['repeated']}+{doc['extra']}"
            frame = rows[key]
            evidence.compare(case, doc, frame)
            for field, value in (
                ("readback", "-"),
                ("physical", True),
                ("approved", True),
                ("assignment", "mixed"),
                ("implementation", "rtl"),
                ("extra", 0),
                ("models", {}),
                ("ordered_words", "x"),
                ("command_bytes", "y"),
                ("injected", doc["injected"][:-1]),
            ):
                with (
                    self.subTest(case=case, field=field),
                    self.assertRaises(ValueError),
                ):
                    evidence.compare(case, {**doc, field: value}, frame)

    def test_online_archive(self):
        job = {
            "id": evidence.JOB,
            "run_id": evidence.RUN,
            "head_sha": evidence.SOURCE,
            "status": "completed",
            "conclusion": "success",
            "name": "preload (swapped)",
        }
        jobs = {"jobs": [job]}
        rows = [
            {
                "title": "Dispersed launch order",
                "message": json.dumps(readback.reference(case)),
            }
            for case in evidence.DIGESTS
        ]
        self.assertEqual(set(evidence.capture(jobs, rows)), set(evidence.DIGESTS))
        for changed in (rows * 2, rows[:-1]):
            with self.assertRaises(ValueError):
                evidence.capture(jobs, changed)
        edited = copy.deepcopy(rows)
        edited[-1]["message"] = "{}"
        with self.assertRaises(ValueError):
            evidence.capture(jobs, edited)
        for key, value in (("head_sha", "-"), ("id", 0), ("conclusion", "failure")):
            with self.assertRaises(ValueError):
                evidence.capture({"jobs": [{**job, key: value}]}, rows)


if __name__ == "__main__":
    unittest.main()
