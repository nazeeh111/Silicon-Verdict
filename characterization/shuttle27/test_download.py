"""Only public bytes at the frozen digest may be persisted."""

import subprocess
import tempfile
import unittest
from hashlib import sha1
from pathlib import Path
from unittest.mock import patch

from . import inputs


class Recovery(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.path = Path(self.root.name)
        self.filename = "mux/rtl/fixture.v"
        self.payload = b"module fixture(); endmodule\n"
        header = f"blob {len(self.payload)}\x00".encode("ascii")
        self.row = {
            "bytes": len(self.payload),
            "sha256": inputs.digest(self.payload),
            "blob": sha1(header + self.payload).hexdigest(),
        }
        self.repos = {"mux": ["TinyTapeout/tt-multiplexer", "a" * 40]}
        self.saved = self.path / self.filename
        self.error = subprocess.CalledProcessError(22, ["curl"])

    def attempt(self, fetch=True):
        inputs.one(self.filename, self.row, self.repos, fetch)

    def test_recover_and_read_back(self):
        for error in [self.error, subprocess.TimeoutExpired("curl", 960)]:
            with (
                tempfile.TemporaryDirectory() as tmp,
                patch.object(inputs, "DATA", Path(tmp)),
                patch.object(
                    inputs.subprocess, "check_output", side_effect=[error, self.payload]
                ) as reader,
            ):
                self.attempt()
                self.assertEqual(reader.call_count, 2)
                args = reader.call_args_list[-1].args[0]
                self.assertIn("Accept: application/vnd.github.raw+json", args)
                self.assertEqual(
                    args[-1],
                    "https://api.github.com/repos/TinyTapeout/tt-multiplexer/git/blobs/"
                    + self.row["blob"],
                )
                self.attempt(fetch=False)
                self.assertEqual(reader.call_count, 2)
                self.assertEqual((Path(tmp) / self.filename).read_bytes(), self.payload)

    def test_reject_wrong_received_content_without_fallback(self):
        damaged = self.payload.replace(b"fixture", b"missing")
        for outcomes in ([damaged, self.payload], [self.error, damaged]):
            with (
                patch.object(inputs, "DATA", self.path),
                patch.object(
                    inputs.subprocess, "check_output", side_effect=outcomes
                ) as reader,
            ):
                with self.assertRaisesRegex(ValueError, "public object"):
                    self.attempt()
                self.assertFalse(self.saved.exists())
                self.assertEqual(reader.call_count, 1 if outcomes[0] == damaged else 2)

    def test_no_replacement(self):
        with (
            patch.object(inputs, "DATA", self.path),
            patch.object(inputs.subprocess, "check_output") as reader,
        ):
            self.saved.parent.mkdir(parents=True)
            self.saved.write_bytes(b"prior")
            with self.assertRaisesRegex(ValueError, "public object"):
                self.attempt()
            self.assertEqual(self.saved.read_bytes(), b"prior")
            reader.assert_not_called()

    def test_terminal_failures(self):
        for events in (
            [subprocess.CalledProcessError(63, "curl")],
            [self.error, self.error],
        ):
            with (
                patch.object(inputs, "DATA", self.path),
                patch.object(
                    inputs.subprocess, "check_output", side_effect=events
                ) as reader,
            ):
                with self.assertRaises(subprocess.CalledProcessError):
                    self.attempt()
                self.assertFalse(self.saved.exists())
                self.assertEqual(reader.call_count, len(events))
