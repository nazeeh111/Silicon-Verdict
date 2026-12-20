"""Refuse changed assignments, incomplete control files and failed replays."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from manufacturing.records import formatted

from . import evidence as e


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.doc = e.check(e.ROOT)

    def test_local_scans(self):
        self.assertEqual(formatted(self.doc), (e.ROOT / "summary.json").read_bytes())
        self.assertEqual(len(self.raw), 5)
        for payload in self.raw.values():
            self.assertEqual(
                [len(payload[f"fault-{j}.bin"]) for j in range(4)],
                [32256, 0, 2304, 2304],
            )
            self.assertFalse(json.loads(payload["trial.json"])["upstream_generator"])
        self.assertEqual(
            self.raw["left-source"]["fault-0.bin"],
            self.raw["substitute"]["fault-0.bin"],
        )

    def test_missing_and_exchanged_trials(self):
        with TemporaryDirectory(ignore_cleanup_errors=True) as name:
            folder = Path(name)
            for case, files in self.raw.items():
                (folder / case).mkdir()
                for filename, content in files.items():
                    if (case, filename) != ("left-source", "fault-1.bin"):
                        (folder / case / filename).write_bytes(content)
            with self.assertRaises(FileNotFoundError):
                e.check(folder)
            (folder / "left-source" / "fault-1.bin").write_bytes(b"")
            (folder / "left-source" / "fault-0.bin").write_bytes(
                self.raw["right-source"]["fault-0.bin"]
            )
            with self.assertRaises(ValueError):
                e.check(folder)

    def test_fault_labels(self):
        row = self.raw["left-source"]
        for which in range(4):
            with self.assertRaises(ValueError):
                e.inspect_fault(
                    which,
                    row[f"fault-{which}.bin"],
                    row[f"fault-{(which + 1) % 4}.log"],
                    False,
                )
        with self.assertRaises(ValueError):
            e.inspect_fault(1, b"\x00", row["fault-1.log"], False)

    def test_linux_digest(self):
        job = {
            "id": e.JOB,
            "head_sha": e.REVISION,
            "name": "identity",
            "status": "completed",
            "conclusion": "success",
            "run_id": e.RUN,
        }
        note = {
            "title": "Selector identity",
            "annotation_level": "notice",
            "message": e.PINNED,
        }
        raw = formatted(self.doc)
        e.provenance({"jobs": [job]}, [note], raw)
        for key, val in (
            ("id", 1),
            ("head_sha", "wrong"),
            ("status", "queued"),
            ("name", "wrong"),
            ("conclusion", "failure"),
        ):
            with self.assertRaises(ValueError):
                e.provenance({"jobs": [{**job, key: val}]}, [note], raw)
        for notes in (
            [],
            [note, note],
            [{**note, "message": "a" * 64}],
            [{**note, "annotation_level": "warning"}],
        ):
            with self.assertRaises(ValueError):
                e.provenance({"jobs": [job]}, notes, raw)
        with self.assertRaises(ValueError):
            e.provenance({"jobs": [job]}, [note], raw + b" ")


if __name__ == "__main__":
    unittest.main()
