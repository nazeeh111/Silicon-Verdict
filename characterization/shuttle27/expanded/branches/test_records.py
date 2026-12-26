"""Refuse altered placement, model attribution, archive contents and return data."""

import io
import unittest
import zipfile
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from manufacturing.records import digest

from . import records as r


class Public(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = r.read("receipts.json", r.LOG)
        cls.body = r.read("assembly.json", r.trial.INPUTS)
        cls.data = r.earlier.expected_streams()
        with TemporaryDirectory() as tmp, patch.object(r.panel.s, "CACHE", Path(tmp)):
            cls.payload = r.files(cls.doc, cls.body, cls.data)

    def test_model(self):
        change = deepcopy(self.doc)
        change["trials"]["routed"]["flags"].pop()
        with self.assertRaisesRegex(ValueError, "attribution"):
            r.files(change, self.body, self.data)
        change = deepcopy(self.doc)
        change["trials"]["cells"]["physical"] = True
        with self.assertRaisesRegex(ValueError, "evidence"):
            r.files(change, self.body, self.data)

    def test_placement(self):
        change = deepcopy(self.doc)
        change["placement"]["templates"][7]["sites"].pop()
        with self.assertRaisesRegex(ValueError, "configuration"):
            r.files(change, self.body, self.data)

    def test_scan(self):
        change = dict(self.data)
        change["preload.bin"] = change["preload.bin"][:-108]
        with self.assertRaisesRegex(ValueError, "streams"):
            r.files(self.doc, self.body, change)
        change = deepcopy(self.doc)
        change["trials"]["routed"]["relocated"]["logs"].pop("3")
        with self.assertRaisesRegex(ValueError, "coverage"):
            r.files(change, self.body, self.data)
        change = deepcopy(self.doc)
        change["trials"]["ideal"]["reference"]["logs"]["1"]["lines"][0] = "PASS"
        with self.assertRaisesRegex(ValueError, "process bytes"):
            r.files(change, self.body, self.data)

    def test_zip(self):
        def archive(data):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                for k, v in data.items():
                    z.writestr(k, v)
            b = buf.getvalue()
            return b, {"bytes": len(b), "sha256": digest(b)}

        old = self.payload["routed"]
        self.assertEqual(old["build.log"], b"")
        good = old
        blob, pin = archive(good)
        self.assertEqual(r.compare(blob, pin, old), digest(b""))
        with self.assertRaisesRegex(ValueError, "ZIP identity"):
            r.compare(blob[:-1], pin, old)
        with self.assertRaisesRegex(ValueError, "ZIP members"):
            r.compare(*archive({**good, "unexpected": b""}), old)
        with self.assertRaisesRegex(ValueError, "differs in build.log"):
            r.compare(*archive({**good, "build.log": b"unexpected warning"}), old)
        with self.assertRaisesRegex(ValueError, "differs in observed.bin"):
            r.compare(*archive({**good, "observed.bin": b"invalid"}), old)
