"""Tiny independent release, corruption and draft controls. No network I/O."""

import json
import os
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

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

    def test_command_line_attach_and_receipt(self):
        """Exercise the real parser and driver with entirely local HTTP and Git fakes."""
        import contextlib
        import io
        import runpy
        import sys

        rows = rr.validate(self.dst, revision)
        pin = rr.witness(revision, rows)
        record = {
            "id": 33,
            "tag_name": "v1.1.0-rc.1",
            "target_commitish": revision,
            "draft": True,
            "prerelease": True,
            "assets": [],
        }
        program = Path(rr.__file__)
        values = {
            "GITHUB_REPOSITORY": rr.REPO,
            "GITHUB_REF": "refs/heads/main",
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_SHA": revision,
            "GH_TOKEN": "fixture",
            "GITHUB_ACTIONS": "true",
        }

        def git(*args):
            return {
                ("rev-parse", "HEAD"): (revision + "\n").encode(),
                ("status", "--porcelain", "--untracked-files=no"): b"",
                (
                    "show",
                    revision + ":scripts/research_release.py",
                ): program.read_bytes(),
            }[args]

        def get(args):
            self.assertEqual(args, ["gh", "api", f"repos/{rr.REPO}/releases/33"])
            return json.dumps(record).encode()

        def command(*args):
            log = io.StringIO()
            with (
                patch.object(sys, "argv", [str(program), *map(str, args)]),
                contextlib.redirect_stdout(log),
            ):
                runpy.run_path(str(program), run_name="__main__")
            return log.getvalue()

        with (
            patch.dict(os.environ, values),
            patch.object(rr.portable, "git", git),
            patch.object(rr.subprocess, "check_output", get),
            patch.object(rr.http.client, "HTTPSConnection") as connection,
        ):
            server = connection.return_value
            response = server.getresponse.return_value
            response.status = 201

            def upload(method, endpoint, *, body, headers):
                self.assertEqual(method, "POST")
                start = f"/repos/{rr.REPO}/releases/33/assets?name="
                self.assertTrue(endpoint.startswith(start))
                payload = body.read()
                name = endpoint[len(start) :]
                self.assertEqual(len(payload), int(headers["Content-Length"]))
                row = {
                    "name": name,
                    "size": len(payload),
                    "digest": "sha256:" + sha256(payload).hexdigest(),
                    "state": "uploaded",
                }
                record["assets"].append(row)
                response.read.return_value = json.dumps(row).encode()

            server.request.side_effect = upload
            output = command("check", self.dst)
            lines = [
                line.split("::")[-1]
                for line in output.splitlines()
                if line.startswith("::notice title=Verified download inventory::")
            ]
            self.assertEqual([json.loads(line) for line in lines], [pin])
            self.assertIn("DRAFT_CHECKED", command("attach", self.dst, 33))
            self.assertEqual(record["assets"][-1]["name"], rr.DOWNLOADS)
            self.assertIn("DRAFT_CHECKED", command("attach", self.dst, 33))
            self.assertEqual(server.request.call_count, len(rows))
            self.assertEqual(record["draft"], True)
            metadata = self.base / "release-api.json"
            proof = self.base / "check.json"
            write_json(metadata, record)
            write_json(proof, pin)
            self.assertIn(
                "HOSTED_METADATA",
                command("hosted", metadata, proof, record["tag_name"], 33, "--draft"),
            )
            with self.assertRaisesRegex(ValueError, "different hosted prerelease"):
                command("hosted", metadata, proof, record["tag_name"], 33)
            record["draft"] = False
            write_json(metadata, record)
            self.assertIn(
                "HOSTED_METADATA",
                command("hosted", metadata, proof, record["tag_name"], 33),
            )

    def test_receipt_detects_sizes_names_and_pins(self):
        rows = rr.validate(self.dst, revision)
        pin = rr.witness(revision, rows)
        tag = "v1.1.0-rc.1"
        assets = [
            {"name": k, "size": s, "digest": "sha256:" + h, "state": "uploaded"}
            for k, (s, h) in sorted(rows.items())
        ]
        record = {
            "id": 27,
            "tag_name": tag,
            "target_commitish": revision,
            "draft": False,
            "prerelease": True,
            "assets": assets,
        }

        def verify(change, lock=pin):
            return rr.hosted({**record, **change}, lock, revision, 27, tag, False)

        self.assertEqual(verify({"assets": list(reversed(assets))}), pin)
        for altered in (
            {"target_commitish": "main"},
            {"prerelease": False},
            {"draft": True},
            {"id": 26},
            {"tag_name": "v1.1.0-rc.2"},
            {"assets": assets[:-1]},
            {"assets": assets + [assets[0]]},
        ):
            with self.assertRaises(ValueError):
                verify(altered)
        for change in (
            {"name": "bad/path"},
            {"name": "z.bin"},
            {"size": True},
            {"size": assets[0]["size"] + 1},
            {"state": "starter"},
            {"digest": "sha256:" + "0" * 64},
        ):
            with self.assertRaises(ValueError):
                verify({"assets": [{**assets[0], **change}, *assets[1:]]})
        for field in pin:
            with self.assertRaises(ValueError):
                verify({}, {**pin, field: None})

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


class Delivery(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name)
        self.expected = {}
        for name in ("a.bin", "z.pdf", rr.DOWNLOADS):
            content = ("fixture " + name).encode()
            (self.root / name).write_bytes(content)
            self.expected[name] = (len(content), sha256(content).hexdigest())
        self.record = {
            "id": 42,
            "draft": True,
            "prerelease": True,
            "tag_name": "v0.1.0-rc.1",
            "target_commitish": revision,
            "assets": [],
        }
        self.mock = patch.object(rr, "upload", side_effect=self.receive).start()
        self.pause = patch.object(rr.time, "sleep").start()
        self.addCleanup(patch.stopall)

    def receive(self, number, path, size):
        self.assertEqual(number, 42)
        self.assertEqual(self.expected[path.name][0], size)
        self.assertNotIn(path.name, [v["name"] for v in self.record["assets"]])
        row = {
            "name": path.name,
            "size": size,
            "state": "uploaded",
            "digest": "sha256:" + rr.digest(path),
        }
        self.record["assets"].append(row)
        return row

    def send(self):
        rr.transfer(self.root, self.expected, lambda: self.record, 42, revision)

    def test_interrupted(self):
        self.receive(42, self.root / "z.pdf", self.expected["z.pdf"][0])
        self.send()
        self.assertEqual(
            [call.args[1].name for call in self.mock.call_args_list],
            ["a.bin", rr.DOWNLOADS],
        )
        self.send()
        self.assertEqual(self.mock.call_count, 2)
        rr.compare(self.record["assets"], self.expected)

    def test_changed_or_foreign_file(self):
        item = self.receive(42, self.root / "z.pdf", self.expected["z.pdf"][0])
        for data in (
            {"name": "external"},
            {"state": "starter"},
            {"digest": None},
            {"size": 1},
        ):
            self.record["assets"] = [dict(item, **data)]
            with self.assertRaises(ValueError):
                self.send()
        self.assertFalse(self.mock.called)

    def test_post_commit_disconnect(self):
        def lost(*args):
            self.receive(*args)
            raise ConnectionResetError("connection closed after commit")

        self.mock.side_effect = lost
        self.send()
        self.assertEqual(self.mock.call_count, 3)

    def test_disconnect_before_write(self):
        self.mock.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.send()
        self.assertEqual(self.mock.call_count, 3)
        self.assertEqual(self.record["assets"], [])

    def test_state_change(self):
        def changed(*args):
            item = self.receive(*args)
            self.record["draft"] = False
            return item

        self.mock.side_effect = changed
        with self.assertRaisesRegex(ValueError, "matching prerelease"):
            self.send()
        self.assertEqual(self.mock.call_count, 1)

    def test_lost_file_and_local_drift(self):
        def changed(*args):
            item = self.receive(*args)
            self.record["assets"] = []
            return item

        self.mock.side_effect = changed
        with self.assertRaisesRegex(ValueError, "lost"):
            self.send()
        (self.root / "a.bin").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "local asset"):
            self.send()

    def test_binary_upload_contract(self):
        patch.stopall()
        path = self.root / "z.pdf"
        with (
            patch.dict(os.environ, {"GH_TOKEN": "fixture"}),
            patch.object(rr.http.client, "HTTPSConnection") as connection,
        ):
            server = connection.return_value
            response = server.getresponse.return_value
            received = []

            def send(method, endpoint, *, body, headers):
                self.assertEqual(method, "POST")
                self.assertEqual(
                    endpoint,
                    "/repos/nazeeh111/Silicon-Verdict/releases/42/assets?name=z.pdf",
                )
                self.assertEqual(headers["Content-Length"], str(path.stat().st_size))
                self.assertEqual(headers["Content-Type"], "application/pdf")
                received.append(body.read())

            server.request.side_effect = send
            response.status = 201
            response.read.return_value = b'{"name":"z.pdf"}'
            self.assertEqual(
                rr.upload(42, path, path.stat().st_size), {"name": "z.pdf"}
            )
            self.assertEqual(received, [path.read_bytes()])
            self.assertEqual(connection.call_args.args[0], "uploads.github.com")
            self.assertTrue(server.close.called)
            response.status = 302
            with self.assertRaisesRegex(ValueError, "302"):
                rr.upload(42, path, path.stat().st_size)
            response.status = 502
            with self.assertRaises(ConnectionError):
                rr.upload(42, path, path.stat().st_size)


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
