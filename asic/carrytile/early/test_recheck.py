"""Check the rerun with its original reference and reject mismatched metadata."""

import json
import unittest

from manufacturing.records import digest

from . import process_reports, recheck


class Repeat(unittest.TestCase):
    def test_original(self):
        raw, same = recheck.recover()
        self.assertTrue(same)
        prior = recheck.earlier()
        self.assertEqual(raw["bare"], prior)
        report = json.loads(raw["networks"])
        self.assertEqual(report["networks"]["bare"]["capacitors"], 245254)
        self.assertEqual(report["networks"]["filler"]["capacitors"], 241171)
        self.assertEqual(report["networks"]["bare"]["text_sha256"], digest(prior))
        self.assertEqual(json.loads(raw["bare-checks"])["drc"]["markers"], 4)
        self.assertEqual(json.loads(raw["filler-checks"])["drc"]["markers"], 0)
        with self.assertRaisesRegex(ValueError, "device records"):
            recheck.validate({"bare": raw["bare"]})

    def test_first_round(self):
        for mode in process_reports.RUNS:
            doc, pick = process_reports.check(mode)
            self.assertEqual(
                set(doc["layouts"]["bare"]["drc"]["violations"]),
                {"M2.j", "M3.j", "M4.j", "TM1.c"},
            )
            issue = mode == recheck.MODE
            self.assertEqual(doc["layouts"]["filler"]["drc"]["markers"], int(issue))
            if issue:
                self.assertEqual(
                    10_961_425_440 - pick["copy"]["layers"]["M2"]["total_nm2"],
                    112126665,
                )
            for item in doc["layouts"].values():
                self.assertEqual(
                    {k: v["match"] for k, v in item["devices"].items()},
                    {"reference": True, "width": False, "flipflop": False},
                )


if __name__ == "__main__":
    unittest.main()
