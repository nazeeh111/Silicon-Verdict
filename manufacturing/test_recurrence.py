"""Independent controls for the two-tile kit and the separate fill experiment."""

import json
import unittest

from . import dsp_fill, recurrence
from .dsp import verify
from .records import digest, formatted, from_zip


class Handoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = recurrence.payload()
        cls.diagnostic = dsp_fill.verify()

    def test_untouched_archives(self):
        reports = verify.audit(self.parts)
        raw = dsp_fill.original()
        self.assertNotEqual(raw, self.diagnostic)
        self.assertEqual(raw, reports["two"]["submission/tt_um_silicon_verdict.gds"])
        for k in reports:
            self.assertEqual(len(reports[k]), 96)
        actual = {
            line.split("  ")[1]: line.split("  ")[0]
            for line in self.parts["SHA256SUMS"].decode().splitlines()
        }
        self.assertEqual(
            actual, {k: digest(v) for k, v in self.parts.items() if k != "SHA256SUMS"}
        )
        self.assertNotIn(digest(self.diagnostic), actual.values())
        official = from_zip(self.parts["original/tt_submission.zip"])
        members = {
            path[3:]: data
            for path, data in official.items()
            if path.startswith("tt_submission/")
        }
        self.assertEqual(len(members), 10)
        self.assertEqual(
            members,
            {k: v for k, v in reports["two"].items() if k.startswith("submission/")},
        )

    def test_diagnostic_never_enters_manufacturing(self):
        source = json.loads((dsp_fill.ROOT / "density.json").read_bytes())["copy"]
        self.assertEqual(source["rules"]["markers"], 0)
        self.assertEqual(source["diagnostic"], digest(self.diagnostic))
        self.assertEqual(
            sum(
                len(rows)
                for rows in dsp_fill.polygons(self.diagnostic, source).values()
            ),
            2729,
        )
        a = source["insert"]["position"]
        for i in [a - 1, a + 2, a + source["insert"]["length"]]:
            corrupt = bytearray(self.diagnostic)
            corrupt[i] ^= 1
            with self.subTest(index=i):
                self.assertRaises(ValueError, dsp_fill.polygons, bytes(corrupt), source)
        for name, value in [
            ("approved_for_submission", True),
            ("decision", "READY"),
            ("physical_observations", 1),
            ("block_drc_markers", 0),
            ("gds_sha256", source["diagnostic"]),
        ]:
            data = json.loads(self.parts["review.json"])
            data[name] = value
            with self.subTest(field=name):
                self.assertRaises(
                    ValueError,
                    verify.audit,
                    {**self.parts, "review.json": formatted(data)},
                )

    def test_source_and_metadata(self):
        for name in [
            "source/src/project.v",
            "original/repeat.zip",
            "signoff/two-manifest.json",
            "original/tt_submission.zip",
        ]:
            variant = dict(self.parts)
            variant[name] += b" "
            with self.subTest(name=name):
                self.assertRaises(ValueError, verify.restore, variant)
        for name in [
            "operator/bench/feedback/profiles.json",
            "experiment/records/monitor.json",
            "checks/deep.json",
        ]:
            with self.subTest(name=name):
                self.assertRaises(
                    ValueError,
                    recurrence.verify_package,
                    {**self.parts, name: self.parts[name] + b" "},
                )


if __name__ == "__main__":
    unittest.main()
