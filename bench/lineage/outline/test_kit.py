"""The outline kit must withhold clearance even when the data files are intact."""

import json
import tempfile
import unittest
from pathlib import Path

from manufacturing.records import digest

from . import check, kit_verify, package


class Kit(unittest.TestCase):
    def test_ledger(self):
        for f, pin in kit_verify.INPUTS.items():
            where = check.DEST if f in ("run.json", "layout.json") else check.stage.ROOT
            self.assertEqual(digest((where / f).read_bytes()), pin, f)
        layout = json.loads((check.DEST / "layout.json").read_bytes())
        data = json.loads((check.DEST / "devices/density.json").read_bytes())
        close = kit_verify.describe(layout, data["diagnostic"]["diagnostic"])
        self.assertEqual(close["decision"], "HOLD")
        for k in (
            "physical",
            "submission_allowed",
            "approved_for_submission",
            "postfill_timing",
        ):
            self.assertIs(close[k], False)
        self.assertIn("HOLD", package.GUIDE)

    def test_noncanonical_names(self):
        for key in (
            "../result",
            "/abc",
            "./b",
            "x/../b",
            "a//a",
            "some:drive",
            "abc\n",
            r"dir\file",
            ".",
            "",
        ):
            with self.assertRaises(ValueError):
                kit_verify.safe(key)
        with self.assertRaises(ValueError):
            kit_verify.inventory({"y/t": b"x", "Y/T": b"z"})

    def test_restore_once(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            dest = Path(t) / "one"
            kit_verify.recover({"devices/a": b"x"}, dest)
            with self.assertRaises(FileExistsError):
                kit_verify.recover({"devices/a": b"y"}, dest)
            self.assertEqual((dest / "devices/a").read_bytes(), b"x")

    def test_modified_programs(self):
        for key in package.scripts():
            with self.assertRaisesRegex(ValueError, "program"):
                package.verify_package({**package.scripts(), key: b"changed"})

    def test_boundary_ledger(self):
        # Exercise the independent recorder without requiring a layout checkout.
        folder = check.DEST / "devices"
        rectangles = json.loads((folder / "rectangles.json").read_bytes())
        doc = json.loads((folder / "density.json").read_bytes())
        fragment = bytes.fromhex("0004070000040400")
        item = doc["diagnostic"]
        item["original"] = digest(fragment)
        item["insert"]["position"] = 0
        # The summary cannot be retained when the base cells are missing.
        with self.assertRaisesRegex(ValueError, "inserted boundaries"):
            kit_verify.check_copy(fragment, rectangles, doc)
        rectangles["TM1"].pop()
        with self.assertRaisesRegex(ValueError, "population"):
            kit_verify.check_copy(fragment, rectangles, doc)
