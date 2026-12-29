"""Compare registered failures with the separately chosen geometry controls."""

import copy
import unittest

from . import device, edge, edge_deck, survey
from . import edge_archive as archive


class Boundary(unittest.TestCase):
    def test_first_failures_stay_visible(self):
        self.assertEqual(set(edge.MODES), set(archive.RECEIPTS))
        self.assertEqual(set(edge.MODES), set(archive.JOBS))
        for mode in edge.MODES:
            old, _ = device.headers(mode)
            prior = old["layouts"]
            self.assertEqual(prior["filler"]["drc"]["markers"], 1)
            receipt, _ = archive.checked(mode, archive.HOME)
            self.assertTrue(receipt["shared_bare"])
            rows = archive.headers(mode)
            self.assertEqual(rows["identity"]["selection_sha256"], edge_deck.LOCK[mode])
            for kind in ("bare", "filler"):
                record = rows[kind + "-checks"]
                self.assertEqual(record["drc"]["markers"], 4 if kind == "bare" else 0)
                self.assertEqual(
                    {k: v["match"] for k, v in record["devices"].items()},
                    survey.EXPECTED,
                )
            for name in device.NETS:
                before = old["networks"][name]["text_sha256"]
                after = rows["networks"]["networks"][name]["text_sha256"]
                self.assertEqual(before == after, name == "bare")
                self.assertEqual(after, receipt["content_sha256"][name])
            self.assertEqual(
                rows["networks"]["numeric"]["bare"], old["numeric"]["bare"]
            )
            altered = copy.deepcopy(rows)
            altered["identity"]["mode"] = "other"
            with self.assertRaisesRegex(ValueError, "identity"):
                archive.verify_headers(
                    mode, {k: archive.formatted(v) for k, v in altered.items()}
                )

    def test_identical_and_changed_members(self):
        value = {name: ("file " + name).encode() for name in archive.FIELDS}
        for bare in (archive.SAME, b"freshly extracted text"):
            value["bare"] = bare
            self.assertEqual(archive.expand(archive.compact(value)), value)
