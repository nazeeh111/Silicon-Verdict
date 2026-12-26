"""Only the two requested percentage digits may change in either project."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from .. import stage as original
from . import stage


class Pair(unittest.TestCase):
    def test_requested_target(self):
        for mode in stage.MODES:
            with TemporaryDirectory() as tmp:
                root = Path(tmp) / "design"
                stage.write(mode, root)
                out = {
                    p.relative_to(root).as_posix(): p.read_bytes()
                    for p in root.rglob("*")
                    if p.is_file()
                }
                baseline = original.files(mode)
                self.assertEqual(out.keys(), baseline.keys())
                for k, prior in baseline.items():
                    key = b'"PL_TARGET_DENSITY_PCT": 82'
                    if k == "src/config.json":
                        self.assertEqual(out[k].count(key), 1)
                    self.assertEqual(
                        out[k].replace(key, b'"PL_TARGET_DENSITY_PCT": 76'),
                        prior.encode(),
                    )
                with self.assertRaises(FileExistsError):
                    stage.write(mode, root)
        with self.assertRaises(ValueError):
            stage.files("carryrace")
