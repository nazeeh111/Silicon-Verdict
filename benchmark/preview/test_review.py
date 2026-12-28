"""Exercise the public rehearsal CLI with real entries and small local controls."""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parent / "example"
PUBLIC = ("--public-fields", "example", "Codex", "GPT-6")


class Preview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.raw = (EXAMPLES / "entry.json").read_bytes()

    def invoke(self, *args, error=None):
        result = subprocess.run(
            [sys.executable, "-B", HERE / "review.py", *args],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertFalse(list(self.root.glob(".sv-open-*")))
        if error:
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(result.stdout, "")
            self.assertIn(error, result.stderr)
            self.assertNotIn("unconfirmed", result.stderr)
            return None
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_example(self):
        first = self.invoke()
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertEqual(first, self.invoke("--out", "preview"))
        report = json.loads(first)
        reference = json.loads((EXAMPLES / "receipt.json").read_bytes())
        for key in ("payload_sha256", "rtl_sha256"):
            self.assertEqual(report[key], reference[key])
        self.assertEqual(report["checked_inputs"], 65536)
        self.assertEqual(report["evidence"], "functional_enumeration")
        self.assertEqual(report["forecast"], json.loads(self.raw)["forecast"])
        self.assertEqual(report["would_add"], "entries/example.json")
        self.assertEqual(
            (self.root / "preview/entries/example.json").read_bytes(), self.raw
        )

    def test_only_requested_bytes(self):
        # Keep unusual whitespace. Reformatting would change the editor's hash.
        raw = (EXAMPLES / "add.json").read_bytes().replace(b"\n", b"\r\n")
        (self.root / "download.json").write_bytes(raw)
        (self.root / "reply.json").write_text("unconfirmed")
        digest = hashlib.sha256(raw).hexdigest()
        args = (
            "download.json",
            "--public-fields",
            "practice_add",
            "Codex",
            "GPT-6",
            "--out",
            "draft",
        )
        self.invoke(
            *args,
            "--sha256",
            hashlib.sha256(self.raw).hexdigest(),
            error="expected SHA-256",
        )
        self.assertFalse((self.root / "draft").exists())
        report = json.loads(self.invoke(*args, "--sha256", digest))
        self.assertEqual(report["payload_sha256"], digest)
        self.assertEqual(report["stage"], "die_pair")
        self.assertEqual(report["evidence"], "functional_enumeration")
        draft = self.root / "draft"
        target = draft / "entries/practice_add.json"
        self.assertEqual(set(draft.rglob("*")), {target.parent, target})
        self.assertEqual(target.read_bytes(), raw)
        self.invoke(*args, error="fresh output")
        self.assertEqual(target.read_bytes(), raw)

    def test_decline_extra_content_and_unconfirmed_identifiers(self):
        obj = json.loads(self.raw)
        path = self.root / "entry.json"
        args = (path, "--out", "draft")
        path.write_bytes(self.raw)
        self.invoke(*args, error="confirm the exact public")
        path.write_text(json.dumps(dict(obj, creator="unconfirmed")))
        self.invoke(*args, *PUBLIC, error="confirm the exact public")
        path.write_text(json.dumps(dict(obj, notes="unconfirmed")))
        self.invoke(*args, *PUBLIC, error="unexpected fields")
        self.assertFalse((self.root / "draft").exists())

    def test_reject_wrong_graph_and_probability(self):
        obj = json.loads(self.raw)
        path = self.root / "entry.json"
        args = (path, *PUBLIC, "--out", "draft")
        path.write_text(json.dumps(dict(obj, nodes=[["add", 0, 1]])))
        self.invoke(*args, error="counterexample a=0, b=1")
        obj["forecast"]["win_ppm"] = 1_000_001
        path.write_text(json.dumps(obj))
        self.invoke(*args, error="win probability")
        self.assertFalse((self.root / "draft").exists())

    def test_leave_checkout_alone(self):
        self.invoke("--out", HERE.parents[1] / "entries", error="outside entries")


if __name__ == "__main__":
    unittest.main()
