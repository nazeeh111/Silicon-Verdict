import unittest
from unittest.mock import patch

from portable import MAIN, PUBLIC, fetch_snapshot, refs, snapshots, validate_manifest


class IndexControls(unittest.TestCase):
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
