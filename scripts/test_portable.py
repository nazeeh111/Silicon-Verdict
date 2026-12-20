import io
import os
import subprocess
import time
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from portable import (
    MAIN,
    PUBLIC,
    fetch_snapshot,
    git,
    object_cache,
    refs,
    seed_public,
    snapshots,
    validate_manifest,
)


class IndexControls(unittest.TestCase):
    def test_archive_timezone(self):
        # Compare real project bytes through the same Git operation used for release.
        root = Path(__file__).resolve().parents[1]
        if not (root / ".git").exists():
            self.skipTest("a source ZIP alone has no Git timestamp")
        head = git("rev-parse", "HEAD").decode().strip()
        stamp = int(git("show", "-s", "--format=%ct", head))
        wanted = list(time.gmtime(stamp)[:6])
        wanted[-1] -= wanted[-1] % 2
        payloads = []
        for zone in ("UTC0", "EST5", "JST-9"):
            with patch.dict(os.environ, {"TZ": zone}):
                payloads.append(git("archive", "--format=zip", head, "paper/main.tex"))
        self.assertEqual(len(set(payloads)), 1)
        with zipfile.ZipFile(io.BytesIO(payloads[0])) as z:
            self.assertEqual(z.comment.decode(), head)
            self.assertEqual(z.getinfo("paper/main.tex").date_time, tuple(wanted))
            self.assertEqual(
                z.read("paper/main.tex"), git("show", head + ":paper/main.tex")
            )

    def test_pinned_batches(self):
        names = {
            MAIN: "b" * 40,
            **{
                f"refs/heads/codex/evidence-{30000000 + j}": str(j) * 40
                for j in range(5)
            },
        }
        chunks = snapshots(names, 2)
        self.assertEqual([len(group) for group in chunks], [2, 2, 2])
        self.assertEqual(chunks[0][0], MAIN)
        with patch("portable.git") as get:
            fetch_snapshot("repo", names, 2)
        self.assertEqual(get.call_count, 3)
        actual = []
        for call in get.call_args_list:
            args = call.args
            self.assertEqual(args[0], "fetch")
            self.assertEqual(call.kwargs["cwd"], "repo")
            self.assertIn("--no-tags", args)
            actual.extend(args[args.index(PUBLIC + ".git") + 1 :])
        self.assertCountEqual(actual, [sha + ":" + key for key, sha in names.items()])
        for value in (0, -1, 1001, 1.25, True):
            with self.assertRaises(ValueError):
                snapshots(names, value)
        with self.assertRaises(ValueError):
            snapshots({**names, "refs/heads/other": "f" * 40}, 1)

    def test_subdivide_incomplete_transfers(self):
        pins = {MAIN: "d" * 40, "refs/heads/codex/evidence-22222222": "7" * 40}
        fail = subprocess.CalledProcessError(1, "git")
        with patch("portable.git", side_effect=[fail, None, fail, None]) as run:
            fetch_snapshot("test", pins, 5)
        attempts = [
            c.args[c.args.index(PUBLIC + ".git") + 1 :] for c in run.call_args_list
        ]
        self.assertEqual(
            attempts, [attempts[0], attempts[0][:1], attempts[0][1:], attempts[0][1:]]
        )
        self.assertEqual(len(attempts[0]), 2)
        self.assertTrue(all("--atomic" in c.args for c in run.call_args_list))
        with (
            patch("portable.git", side_effect=fail) as run,
            self.assertRaises(subprocess.CalledProcessError),
        ):
            fetch_snapshot("test", pins, 1)
        self.assertEqual(run.call_count, 2)

    def test_object_cache_cannot_introduce_local_history(self):
        with TemporaryDirectory() as temp:
            cache = Path(temp) / "test cache.git"
            dest = Path(temp) / "destination.git"
            output = Path(temp) / "data.bundle"
            replica = Path(temp) / "replay.git"
            for repo in (cache, dest):
                subprocess.run(
                    ["git", "init", "--bare", "-q", "--initial-branch=main", str(repo)],
                    check=True,
                )

            def commit(note):
                tree = (
                    subprocess.check_output(["git", "mktree"], input=b"", cwd=cache)
                    .decode()
                    .strip()
                )
                return (
                    git(
                        "-c",
                        "user.name=Test",
                        "-c",
                        "user.email=test@example.invalid",
                        "commit-tree",
                        tree,
                        "-m",
                        note,
                        cwd=cache,
                    )
                    .decode()
                    .strip()
                )

            older = commit("older")
            source = commit("source")
            private = commit("unpublished")
            git("update-ref", MAIN, private, cwd=cache)
            git("update-ref", "refs/heads/codex/kit-12345678", private, cwd=cache)
            pins = {MAIN: source, "refs/heads/codex/evidence-12345678": older}
            with object_cache(cache):
                available = seed_public(dest, pins)
                self.assertEqual(available, set(pins))
                with patch("portable.git") as fn:
                    fetch_snapshot(dest, pins, 4, available)
                    fn.assert_not_called()
                self.assertEqual(refs(git("show-ref", "--heads", cwd=dest)), pins)
                git("bundle", "create", str(output), "--branches", "HEAD", cwd=dest)
            self.assertFalse((dest / "objects/info/alternates").exists())
            subprocess.run(
                ["git", "clone", "--bare", "--quiet", str(output), str(replica)],
                check=True,
            )
            self.assertEqual(refs(git("show-ref", "--heads", cwd=replica)), pins)
            self.assertEqual(
                git("rev-parse", "HEAD", cwd=replica).decode().strip(), source
            )
            self.assertEqual(
                set(git("rev-list", "--all", cwd=replica).decode().splitlines()),
                {source, older},
            )
            self.assertEqual(
                subprocess.check_output(
                    ["git", "cat-file", "--batch-check"],
                    cwd=replica,
                    input=(private + "\n").encode(),
                ).decode(),
                private + " missing\n",
            )

    def test_partial_commit_is_refetched_without_discarding_complete_heads(self):
        # An interrupted download can leave the commit and tree but no blob.
        # Construct this state deliberately without deleting an object.
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            remote, cache, dest, copy = [
                base / (s + ".git") for s in ("public", "borrowed", "stage", "replica")
            ]
            for directory in (remote, cache, dest):
                subprocess.run(
                    [
                        "git",
                        "init",
                        "-q",
                        "--bare",
                        "--initial-branch=main",
                        str(directory),
                    ],
                    check=True,
                )

            def put(repo, kind, raw):
                return (
                    subprocess.check_output(
                        ["git", "hash-object", "-w", "-t", kind, "--stdin"],
                        cwd=repo,
                        input=raw,
                    )
                    .decode()
                    .strip()
                )

            def make(repo, body):
                tree = put(repo, "tree", body)
                person = "Test <test@example.invalid> 1234567890 +0000"
                return put(
                    repo,
                    "commit",
                    f"tree {tree}\nauthor {person}\ncommitter {person}\n\nTrial\n".encode(),
                )

            blob = put(remote, "blob", b"verified data\n")
            structure = b"100644 sample.json\0" + bytes.fromhex(blob)
            complete = make(cache, b"")
            partial = make(cache, structure)
            self.assertEqual(complete, make(remote, b""))
            self.assertEqual(partial, make(remote, structure))
            label = "refs/heads/codex/evidence-10203040"
            names = {MAIN: complete, label: partial}
            for name, revision in names.items():
                git("update-ref", name, revision, cwd=remote)

            with (
                object_cache(cache),
                patch("portable.PUBLIC", remote.with_suffix("").as_uri()),
            ):
                usable = seed_public(dest, names)
                self.assertEqual(usable, {MAIN})
                fetch_snapshot(dest, names, 24, usable, refetch_missing=True)
                self.assertEqual(
                    git("show", partial + ":sample.json", cwd=dest), b"verified data\n"
                )
                self.assertEqual(refs(git("show-ref", "--heads", cwd=dest)), names)
                bundle = base / "verified.bundle"
                git("bundle", "create", str(bundle), "--branches", "HEAD", cwd=dest)
            # An ordinary clone has no access to the borrowed object directory.
            subprocess.run(
                ["git", "clone", "--quiet", "--bare", str(bundle), str(copy)],
                check=True,
            )
            self.assertEqual(
                git("show", partial + ":sample.json", cwd=copy), b"verified data\n"
            )
            self.assertEqual(refs(git("show-ref", "--heads", cwd=copy)), names)

    def test_allowlisted_heads(self):
        names = [
            MAIN,
            "refs/heads/codex/kit-123456789",
            "refs/heads/codex/evidence-123456789",
        ]
        other = [
            "refs/heads/feature",
            "refs/heads/codex/kit-copy",
            "refs/remotes/origin/main",
            "refs/heads/codex/evidence-123456789/fork",
        ]

        def catalog(lines):
            return "".join("a" * 40 + "\t" + name + "\n" for name in lines).encode()

        self.assertEqual(set(refs(catalog(names + other))), set(names))
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            refs(catalog(names + names))
        with self.assertRaisesRegex(ValueError, "incomplete"):
            refs(catalog([MAIN]))

    def test_local_and_remote_git_delimiters(self):
        names = [MAIN, "refs/heads/codex/evidence-123456789"]
        remote = "".join("8" * 40 + "\t" + s + "\n" for s in names).encode()
        self.assertEqual(refs(remote), refs(remote.replace(b"\t", b" ")))
        with self.assertRaisesRegex(ValueError, "malformed"):
            refs(remote + b"123 invalid space\n")

    def test_run_and_file_identity(self):
        desc = {
            "head_sha": "b" * 40,
            "path": ".github/workflows/gds.yaml",
            "html_url": PUBLIC + "/actions/runs/123456789",
            "conclusion": "failure",
            "files": {"test": "c" * 64},
        }

        def inspect(info):
            return validate_manifest(info, "123456789", {"b" * 40}, desc["files"])

        self.assertEqual(inspect(desc)["conclusion"], "failure")
        for change in [
            {"files": {}},
            {"files": {"test": "d" * 64}},
            {"head_sha": "a" * 40},
            {"html_url": "https://example.org/123456789"},
            {"conclusion": "queued"},
        ]:
            with self.assertRaises(ValueError):
                inspect(desc | change)


if __name__ == "__main__":
    unittest.main()
