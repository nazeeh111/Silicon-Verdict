"""Ensure a silent worker's exit reason survives the replay."""

import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import replay


class ProcessFailure(unittest.TestCase):
    def setUp(self):
        root = replay.ROOT / "build" / "replays"
        root.mkdir(exist_ok=True, parents=True)
        work = tempfile.TemporaryDirectory(dir=root, ignore_cleanup_errors=True)
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)

    def check_failure(self, expected):
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaisesRegex(
            RuntimeError, "example failed, see build/replays/"
        ):
            replay.execute("example", "-c __import__('sys').exit(9)", self.folder)
        self.assertIn(expected, output.getvalue())
        self.assertIn(expected, (self.folder / "example.log").read_text())

    def test_empty_exit(self):
        self.check_failure("exit 9, no process output")

    def test_interrupted(self):
        result = subprocess.CompletedProcess(["simulated"], -9)
        with patch.object(replay.subprocess, "run", return_value=result):
            self.check_failure("signal 9, no process output")


if __name__ == "__main__":
    unittest.main()
