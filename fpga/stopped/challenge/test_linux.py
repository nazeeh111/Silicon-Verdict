"""Damage the frozen Linux messages offline. No downloaded files are run."""

import base64
import copy
import json
import unittest
import zlib

from . import evidence, linux, run


class PublicTrace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records, cls.summary = evidence.inspect(evidence.STORE, False)
        cls.jobs = {"jobs": []}
        cls.notes = {}
        for mode, j in linux.JOBS.items():
            cls.jobs["jobs"].append(
                {
                    "id": j,
                    "run_id": linux.RUN,
                    "name": f"uart ({mode})",
                    "status": "completed",
                    "conclusion": "success",
                    "head_sha": linux.REVISION,
                }
            )
            rows = []
            for key, (raw, data) in cls.records.items():
                if not key.startswith(mode + "-"):
                    continue
                for line in run.notices(json.loads(raw), data):
                    prefix, body = line.removeprefix("::notice title=").split("::")
                    rows.append(
                        {
                            "title": prefix,
                            "annotation_level": "notice",
                            "message": body,
                        }
                    )
            cls.notes[j] = list(reversed(rows))

    def test_published(self):
        records = linux.records(self.jobs, self.notes.get)
        self.assertEqual(records, self.records)
        self.assertEqual(self.summary, (evidence.STORE / "summary.json").read_bytes())
        self.assertEqual(len({pair[1] for pair in records.values()}), 4)

    def test_checked_origin(self):
        for field, val in (
            ("id", 0),
            ("run_id", 1),
            ("head_sha", "x"),
            ("status", "queued"),
            ("conclusion", "failure"),
        ):
            changed = copy.deepcopy(self.jobs)
            changed["jobs"][0][field] = val
            with self.assertRaises(ValueError):
                linux.records(changed, self.notes.get)
        key, other = linux.JOBS.values()
        for edit in (self.notes[key][:-1], self.notes[key] * 2, self.notes[other]):
            with self.assertRaises(ValueError):
                linux.records(self.jobs, {**self.notes, key: edit}.get)

    def test_inconsistent_body(self):
        raw, wire = self.records["four-decoded"]
        record = json.loads(raw)
        for field, val in (
            ("controller", "exchange4"),
            ("inputs", {}),
            ("inputs", {"post.v": "0" * 64}),
            ("approved", True),
            ("physical", 0),
            ("frames", 289),
            ("bank", "exchange4"),
            ("evidence", "board"),
            ("stimulus", "x"),
            ("controls", []),
            ("image", None),
        ):
            with self.assertRaises(ValueError):
                evidence.compare("four-decoded", {**record, field: val}, wire)
        for candidate in (wire[:-1], wire + wire, wire[1:] + wire[:1]):
            with self.assertRaises(ValueError):
                evidence.compare("four-decoded", record, candidate)

    def test_compressed_member(self):
        for name in run.RUNS[:2]:
            raw = self.records[name][1]
            zipdata = zlib.compress(raw)
            for blob in (
                zipdata + zipdata,
                zipdata[:-1],
                b"corrupt",
                zlib.compress(raw * 2),
            ):
                with self.assertRaises(ValueError):
                    linux.extract(base64.b64encode(blob).decode("ascii"))


if __name__ == "__main__":
    unittest.main()
