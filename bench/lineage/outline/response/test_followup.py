"""Challenge matched extraction summaries without invoking an external timing tool."""

import copy
import json
import unittest

from . import audit, followup


class Followup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = json.loads((audit.BASE / "initial/summary.json").read_bytes())
        cls.runs = {
            k: json.loads((followup.ROOT / k / "summary.json").read_bytes())
            for k in followup.HASHES
        }

    def test_registered_results(self):
        self.assertEqual(
            followup.compare_to_initial(self.reference, self.runs),
            {"setter": "bare", "lef": "archive", "via": "archive"},
        )

    def test_inputs_must_be_distinct(self):
        original = copy.deepcopy(self.reference)
        inventories = original["electrical"]["inventories"]
        inventories["archive"] = inventories["bare"]
        with self.assertRaisesRegex(ValueError, "indistinct"):
            followup.compare_to_initial(original, self.runs)

    def test_all_outputs_count(self):
        for case in (
            "endpoint",
            "geometry",
            "diagnostics",
            "repeat",
            "control",
            "qualification",
            "roster",
        ):
            with self.subTest(case=case), self.assertRaises(ValueError):
                runs = copy.deepcopy(self.runs)
                trial = runs["lef"]
                if case == "endpoint":
                    paths = trial["reports"]["filler/tt"]["endpoints"]
                    next(iter(paths.values()))["path_sha256"] = "0" * 64
                elif case == "geometry":
                    trial["electrical"]["inventories"]["filler"]["stable_sha256"] = (
                        "1" * 64
                    )
                elif case == "diagnostics":
                    trial["reports"]["archive/ff"]["diagnostic_sha256"].popitem()
                elif case == "repeat":
                    trial["reports"]["repeat/ss"]["flagged"].append("pulse.rpt")
                elif case == "control":
                    runs["setter"]["comparisons"]["scaled"]["different_slacks"] = 0
                elif case == "qualification":
                    runs["via"]["qualified_fresh_comparison"] = False
                elif case == "roster":
                    del runs["setter"]
                followup.compare_to_initial(self.reference, runs)


if __name__ == "__main__":
    unittest.main()
