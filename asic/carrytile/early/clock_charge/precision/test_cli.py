"""Acceptance tests for the same command paths used by the offline kit."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from . import cli


class Command(unittest.TestCase):
    def invoke(self, *args, invalid=False):
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            if invalid:
                with self.assertRaises(SystemExit) as exc:
                    cli.main(args)
                self.assertEqual(exc.exception.code, 2)
                self.assertEqual(out.getvalue(), "")
                return err.getvalue()
            cli.main(args)
        self.assertEqual(err.getvalue(), "")
        return out.getvalue()

    def test_empty_paths_never_trigger_a_different_mode(self):
        with (
            patch.object(
                cli, "replay", side_effect=AssertionError("unexpected study replay")
            ),
            patch(
                __package__ + ".choose.optimize",
                side_effect=AssertionError("unexpected search"),
            ),
        ):
            for argv in [
                ("--panel", ""),
                ("--panel", "file", "--check", ""),
                ("--panel", "file", "--budget", "1", "--check", ""),
            ]:
                self.assertIn("nonempty", self.invoke(*argv, invalid=True))

    def test_saved_query_and_fresh_error(self):
        with tempfile.TemporaryDirectory() as td:
            data = Path(td) / "input.json"
            proof = Path(td) / "proof.json"
            data.write_bytes(self.invoke("--example-panel").encode())
            base = ("--panel", str(data))
            blob = self.invoke(
                *base, "--budget", "5", "--error-ff", ".0002159", "--json"
            )
            proof.write_text(blob)
            with patch(
                __package__ + ".choose.optimize",
                side_effect=AssertionError("verification ran the optimizer"),
            ):
                check = (*base, "--check", str(proof))
                self.assertIn("the sign is determined", self.invoke(*check))
                self.assertIn(
                    "0.000216 fF zero remains possible",
                    self.invoke(*check, "--error-ff", ".000216"),
                )
                self.assertIn(
                    "wire budget", self.invoke(*check, "--budget", "4", invalid=True)
                )
                record = json.loads(blob)
                record["query"]["strict_sign"] = False
                proof.write_text(json.dumps(record))
                self.assertIn(
                    "stored decision differs", self.invoke(*check, invalid=True)
                )
                proof.write_text(blob)
                data.write_bytes(data.read_bytes() + b" ")
                self.assertIn(
                    "different input bytes", self.invoke(*check, invalid=True)
                )
        self.assertFalse(data.exists())

    def test_factors_change_the_best_wire(self):
        data = {
            "schema": "sv-wire-panel-v1",
            "center_ff": "-1/2",
            "target_ff": [1],
            "rows_ff": {"A": [-2], "B": [1]},
            "error_factors": {"A": 4},
        }
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "input.json"
            for scale, winner, limit in [(4, "B", "1/2"), (1, "A", "1")]:
                data["error_factors"]["A"] = scale
                path.write_text(json.dumps(data))
                result = json.loads(
                    self.invoke("--panel", str(path), "--budget", "1", "--json")
                )
                self.assertEqual(result["selection"], [winner])
                self.assertEqual(result["limit_ff"], limit)
