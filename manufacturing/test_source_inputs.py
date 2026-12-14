"""The first practice chip remains byte-reproducible after repository credit edits."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from . import calibration as source
from .records import digest


class Restoration(unittest.TestCase):
    def test_roster_matches_and_no_omitted_input(self):
        roster = json.loads((source.BASE / "roster/roster.json").read_bytes())
        actual = {k: digest(data) for k, data in source.inputs()}
        self.assertEqual(actual, roster["inputs"])
        self.assertEqual(actual["NOTICE"], source.verify_sources()["checks"]["NOTICE"])

    def test_tampered_credit_or_logic_fails(self):
        read = Path.read_bytes
        for member in ("NOTICE", "scripts/designs.py"):
            target = (
                source.BASE / "original/NOTICE"
                if member == "NOTICE"
                else source.ROOT / member
            )
            with (
                self.subTest(member=member),
                patch.object(
                    Path,
                    "read_bytes",
                    lambda p, target=target: read(p) + b"x" if p == target else read(p),
                ),
                self.assertRaisesRegex(ValueError, "different calibration source"),
            ):
                dict(source.inputs())

    def test_locked_generator_and_host_oracle(self):
        scratch = source.ROOT / "build"
        scratch.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=scratch, ignore_cleanup_errors=True) as folder:
            project = source.materialize(Path(folder))
            self.assertEqual(
                (project / "vehicle.json").read_bytes(),
                (source.BASE / "calibration-vehicle.json").read_bytes(),
            )
            self.assertEqual(
                (project / "NOTICE").read_bytes(),
                (source.BASE / "original/NOTICE").read_bytes(),
            )
            with self.assertRaisesRegex(ValueError, "new calibration"):
                source.stage(project)
