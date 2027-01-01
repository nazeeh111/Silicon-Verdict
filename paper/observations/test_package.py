"""Audit the article against the archived model data without invoking TeX."""

import json
import unittest
from fractions import Fraction as F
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
            doc["evidence"], "isolated_capacitor_models_and_exact_access_certificates"
        )
        self.assertEqual(len(doc["inputs"]), 35)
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
            patch.dict(n.REFS, {"dual": "https://example.org/unverified"}),
            self.assertRaisesRegex(ValueError, "unverified link dual"),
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

    def test_printed_tables_and_screen(self):
        from asic.carrytile.early.clock_charge import audit
        from asic.carrytile.early.clock_charge.precision import replay

        tables, ratios = n.build_rows()
        self.assertEqual(
            {k: len(v) for k, v in tables.items()},
            {
                "PinRows": 6,
                "SearchRows": 3,
                "CostRows": 6,
                "LimitRows": 6,
                "OutageRows": 6,
                "DemoRows": 6,
            },
        )
        self.assertEqual(sum(int(row[2]) for row in tables["CostRows"]), 101)
        self.assertEqual(sum(int(row[-1]) for row in tables["CostRows"]), 66)
        self.assertEqual(
            sum(int(row[-2].replace(",", "")) for row in tables["DemoRows"]), 16791
        )
        self.assertEqual(len(ratios), 6)
        self.assertTrue(F("53.698") < ratios[0][1] < F("53.699"))
        data = audit.read(n.DATA / "carrytile-b112.json.z")[0]
        doc = audit.read(n.STUDY / "thresholds.json.z")[0]
        code = "carrytile-b112/initial-bare"
        problem = replay.Problem(
            code, *audit.decode(data["changes"]["initial-bare"]), set()
        )
        first, survivors = replay.screen(problem, 9, doc["results"][code]["cutoff"])
        row = tables["SearchRows"][-1]
        self.assertEqual([str(first), str(len(survivors))], row[2:4])
        self.assertEqual(
            {replay.label(s) for s in survivors}, set(doc["results"][code]["extra"])
        )
        self.assertEqual(self.files["values.tex"], n.generate())

    def test_rounding_and_figure_scope(self):
        self.assertEqual(n.fmt("-0.00721", 3, -1), "-0.008")
        self.assertEqual(n.fmt("0.00003", 3, 1), "0.001")
        self.assertEqual(n.fmt("53.698", 2), "53.70")
        self.assertEqual(self.tex.count(r"\begin{table}"), 6)
        self.assertEqual(self.tex.count(r"\begin{figure}"), 2)
        self.assertIn(r"\ratios", self.tex)
        for key in n.PAGES:
            self.assertEqual(self.tex.count("\\" + key), 1)
        self.assertEqual(self.record["pages"], 10)
        self.assertEqual(len(n.ANCHORS), 10)

    def test_isolation_and_scope(self):
        self.assertIn("No physical observations are used.", self.tex)
        self.assertIn("contributor credit is provisional", build.FIELDS.read_text())
        self.assertNotIn(".github/", json.dumps(self.record["inputs"]))
        self.assertNotIn("/Users/", self.tex)
        self.assertFalse(
            any(p.startswith(("/", ".", "work/", "build/")) for p in n.inputs())
        )


if __name__ == "__main__":
    unittest.main()
