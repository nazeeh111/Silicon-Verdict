"""Check Git isolation with a real transfer under success and failure."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.temporary_replay import ROOT, temporary


class Transfer(unittest.TestCase):
    def test_admission_and_failure(self):
        def git(env, *args):
            return subprocess.check_output(
                ["git", *args], cwd=ROOT, env=env, text=True
            ).strip()

        prior = os.environ.get("GIT_DIR")
        with tempfile.TemporaryDirectory() as parent:
            source = Path(parent).resolve() / "origin"
            subprocess.run(
                ["git", "init", "--quiet", "--initial-branch=isolated", str(source)],
                check=True,
            )
            doc = source / "record.json"
            payload = (ROOT / "benchmark/sparse/accumulate/freeze.json").read_text()
            doc.write_text(payload)
            git(None, "-C", str(source), "add", "record.json")
            git(
                None,
                "-C",
                str(source),
                "-c",
                "user.name=Replay",
                "-c",
                "user.email=offline@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "--no-verify",
                "-qm",
                "Synthetic local origin",
            )
            for failure in (True, False):
                caught = False
                try:
                    with temporary() as env:
                        path = Path(env["GIT_DIR"])
                        self.assertEqual(
                            git(env, "rev-parse", "--is-bare-repository"), "true"
                        )
                        self.assertEqual(git(env, "for-each-ref"), "")
                        git(
                            env,
                            "fetch",
                            "--quiet",
                            "--no-tags",
                            str(source),
                            "refs/heads/isolated",
                        )
                        self.assertEqual(
                            git(env, "show", "FETCH_HEAD:record.json"), payload.strip()
                        )
                        self.assertEqual(os.environ.get("GIT_DIR"), prior)
                        if failure:
                            raise ValueError("simulate a rejected observation")
                except ValueError:
                    caught = True
                self.assertEqual(failure, caught)
                self.assertFalse(path.exists())
                self.assertEqual(doc.read_text(), payload)


if __name__ == "__main__":
    unittest.main()
