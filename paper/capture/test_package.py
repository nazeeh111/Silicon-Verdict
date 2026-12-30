"""Audit the article against the archived model data without invoking TeX."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import build
from . import numbers as n

source = build.source


class Submission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = build.ARCHIVE.read_bytes()
        cls.files = source.read(cls.archive)
        cls.tex = cls.files["main.tex"].decode("ascii")
        cls.record = json.loads(build.PROOF.read_bytes())

    def test_provenance(self):
        doc = self.record
        self.assertIs(doc["physical"], False)
        self.assertIs(doc["approved"], False)
        self.assertEqual(doc["measurements"], 0)
        self.assertEqual(doc["decision"], "HOLD")
        self.assertEqual(
            doc["evidence"], "retrospective_setup_models_and_functional_simulation"
        )
        self.assertEqual(len(doc["inputs"]), 32)
        self.assertEqual(n.inputs(), doc["inputs"])
        self.assertEqual(n.identity(), doc["input_sha256"])
        self.assertEqual(n.PIN, doc["base_revision"])
        self.assertEqual(source.sha(build.PDF.read_bytes()), doc["pdf_sha256"])
        self.assertEqual(source.sha(self.archive), doc["archive_sha256"])
        self.assertEqual(
            {k: source.sha(v) for k, v in self.files.items()}, doc["files"]
        )
        self.assertEqual(build.FIELDS.read_bytes(), build.worksheet(self.tex, doc))

    def test_archive_and_references(self):
        self.assertEqual(list(self.files), ["main.tex", "values.tex"])
        self.assertEqual(source.included(vars(n), n.HERE), self.files)
        self.assertEqual(self.tex.count(r"\input{"), 1)
        for directive in (
            r"\include{",
            r"\includegraphics",
            r"\write18",
            r"\bibliography{",
        ):
            self.assertNotIn(directive, self.tex)
        self.assertEqual(self.record["references"], n.REFS)
        self.assertEqual(len(n.REFS), 12)
        with (
            patch.dict(n.REFS, {"fast": "https://example.org/unverified"}),
            self.assertRaisesRegex(ValueError, "unverified link fast"),
        ):
            source.included(vars(n), n.HERE)
        for wrong in (
            {**self.files, "extra.pdf": b"%PDF"},
            {"main.tex": self.files["main.tex"]},
            {**self.files, "values.tex": b""},
            {**self.files, "values.tex": b"x" * 65536},
        ):
            with self.assertRaises(ValueError):
                source.read(source.bundle(wrong, build.DATE))

    def test_complete_rows(self):
        tables = n.rows()
        self.assertEqual(sum(map(len, tables.values())), 30)
        self.assertEqual(tables.keys(), n.PAGES.keys())
        self.assertEqual(len(tables), self.record["tables"])
        self.assertEqual(len(n.ANCHORS), self.record["pages"])
        self.assertEqual(self.tex.count(r"\begin{figure}"), self.record["figures"])
        for name in tables:
            self.assertEqual(self.tex.count("\\" + name), 1)
        self.assertEqual(n.generate(), self.files["values.tex"])
        self.assertEqual(tables["CompareRows"][1][:3], ["2", "1/128", "129/8388608"])
        self.assertEqual(sum(int(r[2]) for r in tables["PhaseRows"]), 1000)

    def test_record_changes_are_detected(self):
        # Perturb one public source in memory, leaving all other bytes intact.
        read = Path.read_bytes
        for key, field, value, message in (
            ("existing", "best_single_settings", 63, "retention"),
            ("raw-case", "error_limit_fs", 26803, "timing windows"),
            ("phase", "old_hits", 1, "precision"),
            ("simulation", "timing_simulation", True, "fault controls"),
            ("sampling", "reader_fs", 2001, "sampling inputs"),
            ("outcomes", "model_fs", 24999, "box"),
            ("raw-case", "approved", True, "raw-case"),
            ("phase", "measurements", 1, "phase"),
            ("simulation", "physical", True, "simulation"),
            ("existing", "decision", "GO", "existing"),
        ):
            target = n.DATA / (key + ".json")
            original = json.loads(read(target))
            altered = json.dumps(original | {field: value}).encode()

            def substitute(path, target=target, altered=altered):
                return altered if path == target else read(path)

            with (
                self.subTest(field=field),
                patch.object(Path, "read_bytes", substitute),
                self.assertRaisesRegex(ValueError, message),
            ):
                n.rows()

    def test_write_is_idempotent_and_preserves_prior_output(self):
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d) / "main.tex"
            build.write(dest, b"first")
            build.write(dest, b"first")
            with self.assertRaisesRegex(ValueError, "different file"):
                build.write(dest, b"other")
            self.assertEqual(dest.read_bytes(), b"first")


if __name__ == "__main__":
    unittest.main()
