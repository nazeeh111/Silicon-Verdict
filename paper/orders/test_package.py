"""Source-only checks for the paired-adder paper and its public evidence."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import build
from . import numbers as n


class Submission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = build.SOURCE.read_bytes()
        cls.files = build.latex.read(cls.archive)
        cls.state = json.loads(build.STATE.read_bytes())
        cls.tex = cls.files["main.tex"].decode("ascii")
        cls.tables, cls.values = n.rows()

    def test_publication(self):
        record = self.state
        self.assertEqual(n.sha(self.archive), record["source_sha256"])
        self.assertEqual(n.sha(build.PDF.read_bytes()), record["published_pdf_sha256"])
        self.assertEqual(build.latex.included(vars(n), build.HERE), self.files)
        self.assertEqual(
            {name: n.sha(raw) for name, raw in self.files.items()}, record["files"]
        )
        self.assertEqual(n.inputs(), record["inputs"])
        self.assertEqual(n.identity(), record["inputs_sha256"])
        self.assertEqual(record["registration"], n.PIN)
        self.assertEqual(record["measurements"], 0)
        self.assertIs(record["fabrication_approval"], False)
        self.assertEqual(record["references"], n.REFS)
        self.assertEqual(self.tex.count(r"\begin{figure}"), record["figures"])
        self.assertEqual(self.tex.count(r"\begin{table}"), record["tables"])
        self.assertEqual(len(n.ANCHORS), record["pages"])

    def test_latex_members(self):
        self.assertEqual(list(self.files), ["main.tex", "values.tex"])
        self.assertEqual(self.files["values.tex"], n.generate())
        self.assertEqual(self.tex.count(r"\input{"), 1)
        for k in [r"\include{", r"\includegraphics", r"\write18", r"\bibliography{"]:
            self.assertNotIn(k, self.tex)
        for bad in (
            {**self.files, "main.pdf": b"%PDF"},
            {"main.tex": self.files["main.tex"]},
            {**self.files, "values.tex": b""},
            {**self.files, "main.tex": b"x" * 65536},
        ):
            with self.assertRaises(ValueError):
                build.latex.read(build.latex.bundle(bad, build.STAMP))

    def test_manifest_fields(self):
        fields = build.worksheet(self.tex, self.state)
        self.assertEqual(build.FIELDS.read_bytes(), fields)
        for item in (
            n.ANCHORS[0],
            "No device has been measured.",
            self.state["source_sha256"],
            "provisional",
            "pdfLaTeX",
        ):
            self.assertIn(item.encode(), fields)
        self.assertIn(
            f"{self.state['pages']} pages, {self.state['figures']} figures, {self.state['tables']} tables".encode(),
            fields,
        )
        with self.assertRaises(ValueError):
            build.worksheet(
                self.tex.replace(r"\begin{abstract}", r"\begin{abstract}\emph{test}"),
                self.state,
            )

    def test_wrong_reference(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            (path / "main.tex").write_text(
                self.tex.replace(n.REFS["trace"], "https://example.org/")
            )
            with self.assertRaisesRegex(ValueError, "unverified link trace"):
                build.latex.included(vars(n), path)

    def test_row_and_link_mutations(self):
        for k in n.PAGES:
            self.assertEqual(self.tex.count("\\" + k), 1)
        page_map = {**n.PAGES, "TieRows": 2}
        with (
            patch.object(n, "PAGES", page_map),
            self.assertRaisesRegex(ValueError, "TieRows"),
        ):
            build.compare(build.PDF)
        with (
            patch.object(n, "LINKS", n.LINKS | {"https://example.org/"}),
            self.assertRaisesRegex(ValueError, "link inventory"),
        ):
            build.compare(build.PDF)

    def test_preserve_existing(self):
        with tempfile.TemporaryDirectory() as root:
            f = Path(root) / "paper.tex"
            build.save(f, b"keep")
            build.save(f, b"keep")
            with self.assertRaisesRegex(ValueError, "different existing file"):
                build.save(f, b"changed")
            self.assertEqual(f.read_bytes(), b"keep")


if __name__ == "__main__":
    unittest.main()
