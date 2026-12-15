"""Verify that both requests reuse each original set of signed constraints."""

import unittest

from . import paired


class Transfer(unittest.TestCase):
    def test_all_requests(self):
        scripts = paired.roster()
        self.assertEqual(len(scripts), 690)
        _, _, requests = paired.paths.roster()
        for h, s in scripts.items():
            original = requests[h][1]
            self.assertTrue(s.startswith(original))
            self.assertEqual(s.count("report_checks "), 2)
            self.assertEqual(
                s.count("set_case_analysis "), original.count("set_case_analysis ")
            )
            j, t = [
                line for line in s.splitlines() if line.startswith("report_checks ")
            ]
            self.assertIn("-fields {input_pin}", t)
            self.assertEqual(
                j.split(" -format")[0],
                t.split(" -no_line")[0].replace("-digits 9", "-digits 8"),
            )
        for text in ("", s, s.replace("END_PROBE", "MISSING")):
            with self.assertRaises(ValueError):
                paired.extend(text)


if __name__ == "__main__":
    unittest.main()
