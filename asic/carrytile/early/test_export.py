"""Rebuild all four isolated packages without persisting a second copy."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from . import delivery, export


class Export(unittest.TestCase):
    def test_all(self):
        with tempfile.TemporaryDirectory(prefix="sv-review-only-") as tmp:
            root = Path(tmp).resolve()
            for mode in delivery.RUNS:
                dest = root / mode
                export.export(mode, dest)
                check = subprocess.run(
                    ["shasum", "-a", "256", "-c", "SHA256SUMS"],
                    cwd=dest,
                    capture_output=True,
                    check=True,
                )
                paths = {
                    str(p.relative_to(dest)) for p in dest.rglob("*") if p.is_file()
                }
                self.assertEqual(len(check.stdout.splitlines()), len(paths) - 1)
                self.assertIn("tt_submission/tt_um_silicon_verdict.gds", paths)
                self.assertIn("HOLD.md", paths)
                self.assertNotIn("approved.json", paths)
                with self.assertRaisesRegex(ValueError, "fresh folder"):
                    export.export(mode, dest)


if __name__ == "__main__":
    unittest.main()
