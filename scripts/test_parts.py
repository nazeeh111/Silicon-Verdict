"""Boundary and rejection tests for transporting an unchanged evidence bundle."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import parts


class Pieces(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.base = Path(scratch.name)
        self.archive = bytes(range(251)) * 20
        (self.base / parts.BUNDLE).write_bytes(self.archive)
        sha = hashlib.sha256(self.archive).hexdigest()
        self.receipt = f"{sha}  {parts.BUNDLE}\n"
        (self.base / "SHA256SUMS").write_text(self.receipt)

    def stage(self, width):
        folder = self.base / str(width)
        parts.split(self.base, folder, width)
        (folder / "SHA256SUMS").write_text(self.receipt)
        return folder

    def test_boundaries(self):
        for width in (1004, len(self.archive), len(self.archive) + 1, 502):
            folder = self.stage(width)
            parts.read(folder)
            target = parts.join(folder)
            self.assertEqual(target.read_bytes(), self.archive)
            with self.assertRaisesRegex(ValueError, "already exists"):
                parts.join(folder)
        for wrong in (0, -1, parts.LIMIT, True):
            with self.assertRaises(ValueError):
                self.stage(wrong)

    def test_missing_or_extra(self):
        folder = self.stage(2000)
        (folder / parts.part(1)).rename(folder / parts.part(4))
        with self.assertRaisesRegex(ValueError, "missing or extra"):
            parts.join(folder)
        self.assertFalse((folder / parts.BUNDLE).exists())

    def test_invalid_part(self):
        folder = self.stage(1760)
        filename = folder / parts.part(2)
        filename.write_bytes(bytes(1760))
        with self.assertRaisesRegex(ValueError, "part changed"):
            parts.join(folder)
        self.assertFalse((folder / parts.BUNDLE).exists())
        self.assertEqual(list(folder.glob(".assembling-*")), [])

    def test_reorder_and_wrong_digest(self):
        folder = self.stage(1320)
        path = folder / parts.INDEX
        meta = json.loads(path.read_bytes())
        meta["parts"].reverse()
        path.write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError, "part mismatch"):
            parts.read(folder)
        (folder / "SHA256SUMS").write_text("f" * 64 + "  " + parts.BUNDLE + "\n")
        with self.assertRaisesRegex(ValueError, "does not match"):
            parts.join(folder)

    def test_cannot_replace_digest(self):
        folder = self.stage(1000)
        path = folder / parts.INDEX
        meta = json.loads(path.read_bytes())
        changed = bytes(1000)
        (folder / parts.part(1)).write_bytes(changed)
        meta["parts"][0]["sha256"] = hashlib.sha256(changed).hexdigest()
        path.write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError, "changed bundle"):
            parts.join(folder)
        self.assertFalse((folder / parts.BUNDLE).exists())


if __name__ == "__main__":
    unittest.main()
