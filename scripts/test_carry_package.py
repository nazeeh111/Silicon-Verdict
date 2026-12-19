"""Contract tests for the offline archive. Never execute the candidate input."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import carry_package as kit


class Package(unittest.TestCase):
    def test_archive(self):
        expected = kit.projection()
        body = kit.archive(expected)
        self.assertEqual(body, kit.archive(dict(reversed(expected.items()))))
        self.assertEqual(
            kit.compare(kit.TARGET, body), kit.hashlib.sha256(body).hexdigest()
        )
        with ZipFile(kit.TARGET) as z:
            self.assertEqual(z.namelist(), sorted(expected))
            self.assertEqual({k: z.read(k) for k in z.namelist()}, expected)
            home = z.read("docs/carry/index.html")
            self.assertIn((kit.PAGES + "probes/index.html").encode(), home)
            self.assertIn(b'src="sources.js"', home)
            self.assertNotIn(b'href="../index.html"', home)
            for name in (
                "docs/mark.svg",
                "benchmark/trace/bitproof.py",
                "benchmark/trace/upstream/LICENSE",
            ):
                self.assertIn(name, expected)
            for entry in z.infolist():
                self.assertEqual(entry.external_attr >> 16, 0o100644)
                self.assertEqual(entry.date_time, (1980, 1, 1, 0, 0, 0))
                self.assertNotIn("..", entry.filename.split("/"))
                self.assertFalse(entry.filename.startswith("/"))

    def test_reject(self):
        entries = kit.projection()
        body = kit.archive(entries)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "provided.zip"
            path.write_bytes(body[:-1] + b"X")
            with self.assertRaisesRegex(ValueError, "different offline"):
                kit.compare(path, body)
            link = path.with_suffix(".lnk")
            link.symlink_to(kit.TARGET)
            with self.assertRaisesRegex(ValueError, "different offline"):
                kit.compare(link, body)
            with patch.object(kit.subprocess, "run") as run:
                for change in (
                    {"../evil": b"file"},
                    {"benchmark/trace/faults.py": b"other"},
                ):
                    with self.assertRaisesRegex(ValueError, "different"):
                        kit.exercise(kit.archive({**entries, **change}))
                run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
