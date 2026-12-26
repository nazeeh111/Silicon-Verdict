"""Stage both actual inputs in disposable roots, checking the complete file sets."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from .. import stage as parent
from . import stage as current


class Pair(unittest.TestCase):
    def test_one_change(self):
        self.assertEqual(current.manifest(), current.LOCK.read_bytes())
        for mode in current.MODES:
            original = parent.files(mode)
            with TemporaryDirectory() as tmp:
                root = Path(tmp) / "staged"
                current.write(mode, root)
                seen = {
                    p.relative_to(root).as_posix(): p.read_text()
                    for p in root.rglob("*")
                    if p.is_file()
                }
                self.assertEqual(seen.keys(), original.keys())
                self.assertEqual(
                    [k for k in seen if seen[k] != original[k]], ["src/config.json"]
                )
                path = "src/config.json"
                self.assertEqual(
                    json.loads(seen[path]),
                    dict(json.loads(original[path]), PL_TARGET_DENSITY_PCT=78),
                )
                self.assertEqual(seen["src/project.v"], parent.rtl(mode))
                self.assertEqual(seen["test/tb.sv"], parent.bench(mode))
                with self.assertRaises(FileExistsError):
                    current.write(mode, root)

    def test_wrong_pair(self):
        for mode in ("carrytile", "carrybase78", "carryfliprace", ""):
            with self.assertRaises(ValueError):
                current.files(mode)


if __name__ == "__main__":
    unittest.main()
