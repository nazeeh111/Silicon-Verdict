"""Small publication failures that can be checked without a TeX installation."""

import json
import tempfile
import unittest
from pathlib import Path

import edition as e


class Publication(unittest.TestCase):
    def test_composition(self):
        source = e.compose(e.HERE.parents[1])
        data = e.read(e.TAR)
        e.verify_bib(data)
        self.assertEqual(e.pack(data), e.TAR.read_bytes())
        self.assertEqual(source, {k: v for k, v in data.items() if k != "main.bbl"})
        self.assertEqual(sum(k.endswith(".tex") for k in source), 90)

    def test_wrong_members(self):
        with tempfile.TemporaryDirectory() as d:
            name = Path(d) / "bad.tar.gz"
            for key in (
                "../article.tex",
                "paper/article.tex",
                ".env",
                "main.log",
                "build.py",
            ):
                name.write_bytes(e.pack({key: b"changed"}))
                with self.assertRaises(ValueError):
                    e.read(name)

    def test_missing_figure_or_text(self):
        originals = e.read(e.TAR)
        for name in ("temperature-change.png", "tech-robust.tex"):
            data = originals.copy()
            del data[name]
            with self.assertRaises(ValueError):
                e.verify_bib(data)

    def test_references(self):
        originals = e.read(e.TAR)
        for name, extra in (
            ("main.tex", rb"\cite{no_reference}"),
            ("main.bbl", rb"\bibitem{new}"),
            ("references.bib", b"@article{skygrid,}"),
        ):
            data = originals.copy()
            data[name] += extra
            with self.assertRaises(ValueError):
                e.verify_bib(data)

    def test_digests(self):
        record = json.loads((e.HERE / "publication.json").read_text())
        pdf = (e.HERE.parents[1] / "output/pdf/silicon-verdict-full.pdf").read_bytes()
        e.validate_publication(pdf, record)
        for k in (
            "pdf",
            "archive",
            "parent_sha256",
            "parent_commit",
            "approved",
            "physical",
        ):
            with self.assertRaises(ValueError):
                e.validate_publication(pdf, {**record, k: "alternative"})
        with self.assertRaises(ValueError):
            e.validate_publication(pdf[:-512] + b"%%EOF", record)


if __name__ == "__main__":
    unittest.main()
