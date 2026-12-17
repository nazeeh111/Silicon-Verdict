"""Mutation tests on actual published reports, without running the extraction tools."""

import io
import unittest
from contextlib import redirect_stdout

from . import verify_physical as checker


class Audit(unittest.TestCase):
    def setUp(self):
        self.checks, self.row, _ = checker.read("four")

    def test_all_assignments(self):
        data = {}
        for name in checker.PINS:
            controls, row, _ = checker.read(name)
            checker.verdict(name, row["header"], controls, row["status"])
            checker.networks(row, row["header"]["streams"])
            data[name] = row
        with redirect_stdout(io.StringIO()):
            self.assertEqual(checker.compare(data), 2234428)

    def reject(self):
        with self.assertRaises(ValueError):
            checker.verdict("four", self.row["header"], self.checks, self.row["status"])

    def test_omit_marker(self):
        self.checks["rules"]["violations"] = {}
        self.row["status"]["reported_rules"] = {}
        self.reject()

    def test_wrong_geometry(self):
        self.checks["rules"]["gds"] = checker.read("rim")[1]["header"]["streams"][
            "filler"
        ]
        self.reject()

    def test_claim_merged_density(self):
        self.row["header"]["M2_nm2"] = checker.model.GOAL
        self.row["status"]["M2_nm2"] = checker.model.GOAL
        self.reject()

    def test_weak_control(self):
        self.checks["devices"]["width"]["match"] = True
        self.row["status"]["device_matches"]["width"] = True
        self.reject()

    def test_physical_claim(self):
        self.row["status"]["physical"] = True
        self.reject()

    def network_error(self):
        with self.assertRaises(ValueError):
            checker.networks(self.row, self.row["header"]["streams"])

    def test_duplicate_control(self):
        self.row["networks"]["drawing"] = self.row["networks"]["filler"]
        self.network_error()

    def test_transplant(self):
        self.row["networks"]["filler"] = checker.read("rim")[1]["networks"]["filler"]
        self.network_error()

    def test_count_zero(self):
        self.row["networks"]["bare"]["signs"]["zero"] += 1
        self.network_error()

    def test_hide_extraction_warning(self):
        self.row["networks"]["filler"]["diagnostic_messages"] = 0
        self.network_error()

    def test_hide_intermediate_difference(self):
        data = {name: checker.read(name)[1] for name in checker.PINS}
        data["rim"]["networks"]["bare"] = data["four"]["networks"]["bare"]
        with self.assertRaises(ValueError):
            checker.compare(data)

    def test_different_final_file(self):
        data = {name: checker.read(name)[1] for name in checker.PINS}
        data["rim"]["networks"]["bare"]["text_sha256"] = "a" * 64
        with self.assertRaises(ValueError):
            checker.compare(data)


if __name__ == "__main__":
    unittest.main()
