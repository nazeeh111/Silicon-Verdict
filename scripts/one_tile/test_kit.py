"""Test the exact archive as well as corrupt copies in empty scratch directories."""

import hashlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.one_tile import pack, run


class CompactKit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = pack.projection()
        cls.data = pack.archive(cls.entries)

    def test_published_zip(self):
        current = pack.TARGET.read_bytes()
        with zipfile.ZipFile(io.BytesIO(current)) as archive:
            self.assertEqual(archive.namelist(), sorted(self.entries))
            changed = [
                name
                for name in self.entries
                if archive.read(name) != self.entries[name]
            ]
        self.assertEqual(
            changed, [], "rebuild the one-tile ZIP after changing a bundled input"
        )
        actual = hashlib.sha256(current).hexdigest()
        self.assertEqual(actual, hashlib.sha256(self.data).hexdigest())
        guide = (pack.ROOT / "docs/downloads.md").read_text(encoding="utf-8")
        self.assertIn(f"contains {len(current):,} bytes", guide)
        self.assertIn(f"The expected digest for this edition is `{actual}`", guide)

    def test_content(self):
        self.assertEqual(self.data, pack.archive(dict(reversed(self.entries.items()))))
        self.assertLess(len(self.data), 6 * 1024**2)
        files = {k.removeprefix(pack.PREFIX): v for k, v in self.entries.items()}
        self.assertNotIn(b"ORDERED_LANES", files["asic/carrytile/interface.md"])
        self.assertEqual(
            files["docs/one-tile/layouts.js"],
            (pack.ROOT / "docs/one-tile/layouts.js").read_bytes(),
        )
        self.assertIn(
            b"../../output/pdf/silicon-verdict.pdf", files["docs/one-tile/index.html"]
        )
        self.assertIn(b"../one-tile/index.html", files["docs/bit-lab/index.html"])
        self.assertNotIn(b'href="../index.html"', files["docs/bit-lab/index.html"])
        self.assertIn(b"../bit-lab/index.html", files["docs/sparse/index.html"])
        self.assertNotIn(b'href="../index.html"', files["docs/sparse/index.html"])
        self.assertIn("benchmark/sparse/fanout/records/offsets.csv", files)
        self.assertIn("benchmark/sparse/upstream/LICENSE", files)
        self.assertIn(b"SV_SIGNALS", files["docs/bit-lab/signals.js"])
        self.assertIn(b"SV_READS", files["docs/bit-lab/readbacks.js"])
        self.assertIn(b"--capture", files["run.py"])
        self.assertIn(b"SV_CELLS", files["docs/bit-lab/cell-data.js"])
        self.assertIn(
            "characterization/transient/preload_exchange/side_input/receiver/timing.json",
            files,
        )
        for m in run.MODES:
            self.assertEqual(files[f"rtl/{m}/core.v"], pack.stage.rtl(m).encode())
        with zipfile.ZipFile(io.BytesIO(self.data)) as z:
            self.assertIsNone(z.testzip())
            self.assertTrue(all(k.startswith(pack.PREFIX) for k in z.namelist()))
        with tempfile.TemporaryDirectory() as tmp:
            root = pack.extract(self.data, Path(tmp), self.entries)
            self.assertEqual(run.verify_tree(root), len(files) - 1)
            target = root / "fpga/carrytile/records/carrytile/controller.bin"
            original = target.read_bytes()
            target.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
            with self.assertRaisesRegex(ValueError, "missing or changed"):
                run.verify_tree(root)
            target.write_bytes(original)
            (root / "fpga/carrytile/block.py").write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "unexpected code"):
                run.verify_tree(root)

    def test_reject_substitution(self):
        # Reject foreign entries before writing any member into a fresh directory.
        for path in ("../extra", "sources.txt"):
            wrong = pack.archive({**self.entries, path: b"untracked"})
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaisesRegex(ValueError, "entries"):
                    pack.extract(wrong, Path(tmp), self.entries)
                self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for bad in (
                "../secret",
                "/absolute",
                "folder/./confused",
                "x///y",
                "missing",
            ):
                (root / "SHA256SUMS").write_text("0" * 64 + "  " + bad + "\n")
                with self.assertRaisesRegex(
                    ValueError, "unsafe member|missing or changed"
                ):
                    run.verify_tree(root)
            rows = b""
            for k in ("README.md", "run.py"):
                (root / k).write_bytes(b"example")
                rows += f"{run.sha(b'example')}  {k}\n".encode()
            (root / "SHA256SUMS").write_bytes(rows)
            self.assertEqual(run.verify_tree(root), 2)
            (root / "SHA256SUMS").write_bytes(rows + rows)
            with self.assertRaisesRegex(ValueError, "manifest coverage"):
                run.verify_tree(root)
            (root / "SHA256SUMS").write_bytes(rows)
            (root / "run.py").rename(root / "base")
            (root / "run.py").symlink_to("base")
            with self.assertRaisesRegex(ValueError, "linked member"):
                run.verify_tree(root)


if __name__ == "__main__":
    unittest.main()
