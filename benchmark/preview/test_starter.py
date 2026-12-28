"""Guard the entry download against contamination and stale content."""

import hashlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from . import starter


class ParticipantKitTests(unittest.TestCase):
    def test_exact_clean_zip_and_manifest(self):
        raw = starter.OUTPUT.read_bytes()
        self.assertEqual(raw, starter.pack(starter.members()))
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            self.assertEqual(z.testzip(), None)
            names = [p.removeprefix("sv-open-01/") for p in z.namelist()]
            self.assertEqual(len(names), len(set(names)))
            self.assertEqual(
                [n for n in names if n.startswith("entries/")], ["entries/README.md"]
            )
            self.assertFalse(any("/." in n or n.startswith(".") for n in names))
            listed = z.read("sv-open-01/SHA256SUMS").decode().splitlines()
            self.assertEqual(
                listed,
                [
                    hashlib.sha256(z.read("sv-open-01/" + n)).hexdigest() + "  " + n
                    for n in names
                    if n != "SHA256SUMS"
                ],
            )
            for n in starter.SOURCES:
                if n not in ("docs/studio/index.html", "entries/README.md"):
                    self.assertEqual(
                        z.read("sv-open-01/" + n), (starter.ROOT / n).read_bytes()
                    )
            html = z.read("sv-open-01/docs/studio/index.html")
            self.assertNotIn(b"../index.html", html)
            self.assertIn(b'src="studio.js"', html)

    def test_untrusted_input_never_creates_a_file(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t).resolve()
            for name in ("../escape", "entries/example.json", "benchmark/entry.py"):
                payload = starter.pack(
                    {**starter.members(), name: b"added or modified"}
                )
                with self.subTest(name=name), self.assertRaises(ValueError):
                    starter.unpack(payload, root / "copy")
                self.assertEqual(list(root.iterdir()), [])

    def test_no_replacement_or_linked_output(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t).resolve()
            (root / "known").mkdir()
            (root / "alias").symlink_to(root / "known", target_is_directory=True)
            raw = starter.OUTPUT.read_bytes()
            for path in (root / "known", root / "alias" / "other"):
                with self.assertRaises(ValueError):
                    starter.unpack(raw, path)
            self.assertEqual(list((root / "known").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
