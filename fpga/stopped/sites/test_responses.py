"""Reject altered job identity, serial order and false claims of acceptance."""

import base64
import json
import unittest
import zlib
from collections import Counter

from . import responses as r
from . import transport
from .check import MODES, sha


def example(mode):
    index = {
        "jobs": [
            {
                "id": r.JOBS[mode],
                "head_sha": r.REVISION,
                "run_id": r.RUN,
                "name": "shared (" + mode + ")",
                "status": "completed",
                "conclusion": "success",
            }
        ]
    }
    blob = (r.ROOT / (mode + ".bin")).read_bytes()
    encoded = base64.b64encode(zlib.compress(blob, 9)).decode("ascii")
    notes = [
        {
            "title": "Serial logic bytes",
            "message": json.dumps({"part": 0, "text": encoded, "mode": mode}),
            "annotation_level": "notice",
        }
    ]
    for kind, count, signature, parts in (
        ("logic", 28180480, r.LOGIC[mode], 0),
        ("wire", 50912, sha(blob), 1),
    ):
        doc = {
            "mode": mode,
            "kind": kind,
            "parts": parts,
            "before": transport.BEFORE,
            "bytes": count,
            "sha256": signature,
            "physical": False,
            "approved": False,
            "decision": "HOLD",
        }
        notes.append(
            {
                "title": "Shared circuit result",
                "annotation_level": "notice",
                "message": json.dumps(doc),
            }
        )
    return index, notes, blob


class Serial(unittest.TestCase):
    def test_provenance(self):
        for mode in MODES:
            index, notes, blob = example(mode)
            self.assertEqual(r.extract(mode, index, notes[::-1]), blob)
            for changed in (
                notes[1:],
                notes[:1],
                notes * 2,
                [{**notes[0], "annotation_level": "warning"}, *notes[1:]],
            ):
                with self.assertRaises(ValueError):
                    r.extract(mode, index, changed)
            for k, v in (
                ("head_sha", "bad"),
                ("id", 0),
                ("run_id", 0),
                ("conclusion", "skipped"),
                ("name", "other"),
            ):
                with self.assertRaises(ValueError):
                    r.extract(mode, {"jobs": [{**index["jobs"][0], k: v}]}, notes)
            for k, v in (
                ("approved", True),
                ("physical", 0),
                ("before", "changed"),
                ("sha256", "wrong"),
            ):
                doc = {**json.loads(notes[2]["message"]), k: v}
                with self.assertRaises(ValueError):
                    r.extract(
                        mode,
                        index,
                        [*notes[:2], {**notes[2], "message": json.dumps(doc)}],
                    )

    def test_event_order(self):
        for m in MODES:
            _, _, data = example(m)
            for short in (data[:-1], data + data, data[1184:] + data[:1184]):
                with self.assertRaises(ValueError):
                    r.analyze(m, short)
            packed = zlib.compress(data, 9)
            for bad in (packed[:-1], packed + b"x", zlib.compress(data[:100])):
                with self.assertRaises(ValueError):
                    r.decode(base64.b64encode(bad).decode())

    def test_status(self):
        counts = Counter()
        for mode in MODES:
            _, _, data = example(mode)
            readings = r.analyze(mode, data)["readouts"]
            self.assertEqual(len(readings), 172)
            by_status = Counter(
                row["word"][-2:] for row in readings if row["class"] == "rejected"
            )
            counts.update(by_status)
            value = 33 if mode == "four" else 31
            for n, expect in ((8, value), (9, value + 1)):
                labels = set()
                for j in range(42):
                    frames = [
                        bytes.fromhex(item["word"])
                        for item in readings[4 * j + 1 : 4 * j + 4]
                    ]
                    labels.add(
                        tuple(b[6:14] + (b[15:] if n == 9 else b"") for b in frames)
                    )
                self.assertEqual(len(labels), expect)
        self.assertEqual(counts, {"a9": 8, "a8": 12})


if __name__ == "__main__":
    unittest.main()
