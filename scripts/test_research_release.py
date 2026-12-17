"""Tiny independent release, corruption and draft controls. No network I/O."""

import json
import os
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

import research_release as rr

revision = "a" * 40


def kit_name(label):
    return "silicon-verdict-" + label + ".zip"


def write_json(path, doc):
    path.write_text(json.dumps(doc, sort_keys=True, indent=2) + "\n")


def sums(root, omit=()):
    rows = []
    for path in sorted(root.iterdir()):
        if path.name not in omit:
            rows.append(f"{sha256(path.read_bytes()).hexdigest()}  {path.name}\n")
    return "".join(rows)


def fixture(base):
    kits = {
        kit_name(t): {"approved_for_submission": False} for t in rr.distribute.TESTS
    }
    source = base / "complete"
    target = base / "download"
    source.mkdir()
    names = set(kits) | set(rr.distribute.EXPORTS) | set(rr.distribute.PORTABLE)
    for label in names:
        (source / label).write_bytes(b"small test asset\n" + label.encode())
    write_json(source / rr.portable.INDEX, {"revision": revision})
    expected = {
        name: {
            "bytes": (source / name).stat().st_size,
            "sha256": sha256((source / name).read_bytes()).hexdigest(),
        }
        for name in names
    }
    doc = {
        "schema": "sv-research-release-v1",
        "hardware_measurements": 0,
        "approved_for_submission": False,
        "commit": revision,
        "full_git_snapshot": True,
        "review_kits": kits,
        "files": expected,
    }
    write_json(source / rr.INDEX, doc)
    (source / rr.CHECK).write_text(sums(source))
    rr.parts.split(source, target, size=27)
    for f in source.iterdir():
        if f.name != rr.parts.BUNDLE:
            rr.link(f, target / f.name)
    (target / rr.DOWNLOADS).write_text(sums(target))
    return source, target


class Local(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.src, self.dst = fixture(self.base)

    def resign(self):
        (self.dst / rr.DOWNLOADS).write_text(sums(self.dst, (rr.DOWNLOADS,)))

    def test_all_downloads(self):
        rows = rr.validate(self.dst, revision)
        self.assertEqual(len(rows), len(list(self.dst.iterdir())))
        self.assertEqual(
            rr.parts.join(self.dst).read_bytes(),
            (self.src / rr.parts.BUNDLE).read_bytes(),
        )

    def test_caps_and_identity(self):
        with self.assertRaisesRegex(ValueError, "wrong source"):
            rr.validate(self.dst, "b" * 40)
        f = self.dst / rr.INDEX
        doc = json.loads(f.read_bytes())
        doc["approved_for_submission"] = True
        write_json(f, doc)
        self.resign()
        with self.assertRaisesRegex(ValueError, "hardware status"):
            rr.validate(self.dst, revision)

    def test_changed_payload_even_with_new_download_index(self):
        (self.dst / next(iter(rr.distribute.EXPORTS))).write_bytes(b"changed")
        self.resign()
        with self.assertRaisesRegex(ValueError, "asset differs"):
            rr.validate(self.dst, revision)

    def test_part_changed(self):
        f = self.dst / rr.parts.part(1)
        f.write_bytes(b"x" * f.stat().st_size)
        self.resign()
        with self.assertRaisesRegex(ValueError, "part changed"):
            rr.validate(self.dst, revision)

    def test_unlisted_file(self):
        (self.dst / "private.txt").write_text("unexpected")
        self.resign()
        with self.assertRaisesRegex(ValueError, "transport inventory"):
            rr.validate(self.dst, revision)

    def test_symlink(self):
        (self.dst / "other").symlink_to(self.dst / rr.INDEX)
        with self.assertRaisesRegex(ValueError, "unexpected or oversized"):
            rr.inventory(self.dst)

    def test_shared_and_separate_files(self):
        for enabled in (False, True):
            out = self.base / str(enabled)
            out.mkdir()
            rr.distribute.copy_snapshot(self.src, out, enabled)
            for name in rr.distribute.PORTABLE:
                self.assertEqual(
                    (self.src / name).read_bytes(), (out / name).read_bytes()
                )
                self.assertEqual(
                    os.path.samefile(self.src / name, out / name),
                    enabled and name == rr.parts.BUNDLE,
                )
            with self.assertRaisesRegex(ValueError, "existing destination"):
                rr.distribute.copy_snapshot(self.src, out, enabled)


class Host(unittest.TestCase):
    def test_draft_only(self):
        entry = {
            "id": 17,
            "prerelease": True,
            "draft": True,
            "target_commitish": revision,
            "tag_name": "v0.1.0-rc.1",
        }
        self.assertEqual(rr.remote(entry, revision, 17), entry["tag_name"])
        for change in (
            {"tag_name": "v1.0.0"},
            {"draft": False},
            {"id": 18},
            {"target_commitish": "main"},
            {"prerelease": False},
        ):
            with self.assertRaises(ValueError):
                rr.remote({**entry, **change}, revision, 17)

    def test_digest_and_size(self):
        row = {
            "state": "uploaded",
            "name": "x",
            "digest": "sha256:" + "a" * 64,
            "size": 12,
        }
        wanted = {"x": (12, "a" * 64)}
        rr.compare([row], wanted)
        for altered in (
            [],
            [row, row],
            [dict(row, name="y")],
            [dict(row, state="new")],
            [dict(row, size=13)],
            [dict(row, digest=None)],
            [dict(row, digest="sha256:" + "d" * 64)],
        ):
            with self.assertRaises(ValueError):
                rr.compare(altered, wanted)


if __name__ == "__main__":
    unittest.main()
